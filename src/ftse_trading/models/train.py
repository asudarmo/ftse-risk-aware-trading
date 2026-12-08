"""Tune, fit and compare the return models.

`uv run python -m ftse_trading.models.train` reads the feature parquet in data/interim/ and writes:
outputs/model_comparison.csv (metrics only, publishable), data/interim/predictions.parquet and
data/interim/model_metrics.csv (private). Runs are tracked in MLflow.
"""

import argparse
import os
import time
from pathlib import Path

import mlflow
import numpy as np
import pandas as pd

from ftse_trading.models import data, evaluate
from ftse_trading.models.estimators import MODELS, SEED, Spec

PRIVATE = ["private_mean_net_excess"]
EVALUATED = ["validation", "test"]


def fit(spec: Spec, params: dict, rows: pd.DataFrame):
    model = spec.make(**params)
    return model.fit(rows[spec.columns].to_numpy(), rows[data.TARGET].to_numpy(dtype=int))


def predict(model, spec: Spec, rows: pd.DataFrame) -> np.ndarray:
    return model.predict_proba(rows[spec.columns].to_numpy())[:, 1]


def tune(spec: Spec, train: pd.DataFrame, years: list[int]) -> tuple[dict, float]:
    """The grid point with the best mean daily AUC over the folds."""
    if len(spec.grid) == 1:
        return spec.grid[0], float("nan")
    scores = np.zeros(len(spec.grid))
    for fitting, checking in data.folds(train, years):
        for i, params in enumerate(spec.grid):
            p = predict(fit(spec, params, fitting), spec, checking)
            auc = evaluate.daily_auc(checking["date"], checking[data.TARGET].to_numpy(), p)
            scores[i] += auc.mean() / len(years)
    best = int(np.argmax(scores))
    return spec.grid[best], float(scores[best])


def score(later: pd.DataFrame, p: pd.Series) -> list[dict]:
    """Metrics by period. The threshold is chosen on validation and applied unchanged to test."""
    results, threshold = [], None
    for period in EVALUATED:
        rows = data.check_rows(later, *data.PERIODS[period])
        values = p.loc[rows.index].to_numpy()
        if threshold is None:
            excess = rows[data.EXCESS].to_numpy(dtype=float)
            threshold = evaluate.pick_threshold(rows["date"], values, excess)
        metrics = evaluate.summarise(rows, values, threshold)
        results.append({"period": period, "threshold": threshold, **metrics})
    return results


def run(data_dir: Path, names: list[str], tracking_uri: str, experiment: str) -> pd.DataFrame:
    train = data.load(data_dir, *data.PERIODS["train"])
    later = data.load(data_dir, data.PERIODS["validation"][0], data.PERIODS["test"][1])
    fitting = data.training_rows(train, data.PERIODS["validation"][0])
    print(f"fitting rows {len(fitting)}, later rows {len(later)}", flush=True)

    # The run link MLflow prints holds an emoji, which crashes a Windows console.
    os.environ.setdefault("MLFLOW_SUPPRESS_PRINTING_URL_TO_STDOUT", "true")
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(experiment)
    predictions = later[["ticker", "date"]].copy()
    results = []
    for name in names:
        spec, started = MODELS[name], time.time()
        params, fold_score = tune(spec, train, data.FOLD_YEARS)
        model = fit(spec, params, fitting)
        predictions[name] = predict(model, spec, later)
        with mlflow.start_run(run_name=name):
            mlflow.log_params(
                {
                    **params,
                    "features": len(spec.columns),
                    "every": data.EVERY,
                    "cost": evaluate.COST,
                    "seed": SEED,
                }
            )
            if not np.isnan(fold_score):
                mlflow.log_metric("fold_daily_auc", fold_score)
            for metrics in score(later, predictions[name]):
                row = {"model": name, "params": str(params), "fold_daily_auc": fold_score}
                results.append({**row, **metrics})
                mlflow.log_metrics(
                    {
                        f"{metrics['period']}_{k}": v
                        for k, v in metrics.items()
                        if k not in [*PRIVATE, "period"] and np.isfinite(v)
                    }
                )
        print(f"{name}: {params}, {time.time() - started:.0f}s", flush=True)

    predictions.to_parquet(data_dir / "predictions.parquet", index=False)
    return pd.DataFrame(results)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/interim"))
    parser.add_argument("--models", nargs="*", default=list(MODELS))
    parser.add_argument("--tracking-uri", default="sqlite:///mlflow.db")
    parser.add_argument("--experiment", default="ftse-return-models")
    args = parser.parse_args()
    results = run(args.data_dir, args.models, args.tracking_uri, args.experiment)
    results.to_csv(args.data_dir / "model_metrics.csv", index=False)
    Path("outputs").mkdir(exist_ok=True)
    first = ["model", "period", "params", "fold_daily_auc"]
    results = results[first + [c for c in results.columns if c not in first]]
    results.drop(columns=PRIVATE).to_csv("outputs/model_comparison.csv", index=False)
    shown = ["model", "period", "daily_auc", "precision", "base_rate", "share_picked"]
    print(results[shown].round(4).to_string(index=False))


if __name__ == "__main__":
    main()
