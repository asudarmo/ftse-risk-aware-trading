"""Gate 4 checks: paired validation differences, training AUC and a heavily regularised XGBoost.

`uv run python -m ftse_trading.models.diagnostics` reads data/interim/predictions.parquet and
data/interim/model_metrics.csv from the model run and writes outputs/model_diagnostics.csv
(metrics only, publishable). The regularised XGBoost is tuned on the training folds only.
"""

import argparse
import ast
from pathlib import Path

import numpy as np
import pandas as pd
from xgboost import XGBClassifier

from ftse_trading.features import sets
from ftse_trading.models import data, evaluate
from ftse_trading.models.estimators import MODELS, SEED
from ftse_trading.models.train import fit, predict

PAIRS = [("random_forest", "one_signal"), ("logistic", "one_signal"), ("random_forest", "logistic")]
TREES = [100, 200, 400, 800, 1200]


def regularised(**params) -> XGBClassifier:
    """Shallow trees, a small step, heavy subsampling and a high minimum leaf weight."""
    return XGBClassifier(
        learning_rate=0.01,
        n_estimators=max(TREES),
        min_child_weight=500,
        subsample=0.5,
        colsample_bytree=0.3,
        reg_lambda=20.0,
        tree_method="hist",
        n_jobs=-1,
        random_state=SEED,
        **params,
    )


def mean_auc(rows: pd.DataFrame, p: np.ndarray) -> float:
    return float(evaluate.daily_auc(rows["date"], rows[data.TARGET].to_numpy(), p).mean())


def tune_regularised(train: pd.DataFrame) -> tuple[dict, int, float]:
    """Depth and tree count with the best mean daily AUC over the folds (early stopping by fold)."""
    scores = {}
    for depth in [2, 3]:
        total = np.zeros(len(TREES))
        for fitting, checking in data.folds(train, data.FOLD_YEARS):
            model = regularised(max_depth=depth).fit(
                fitting[sets.FEATURES].to_numpy(), fitting[data.TARGET].to_numpy(dtype=int)
            )
            for i, trees in enumerate(TREES):
                p = model.predict_proba(
                    checking[sets.FEATURES].to_numpy(), iteration_range=(0, trees)
                )[:, 1]
                total[i] += mean_auc(checking, p) / len(data.FOLD_YEARS)
        for trees, value in zip(TREES, total, strict=True):
            scores[(depth, trees)] = value
    (depth, trees), best = max(scores.items(), key=lambda item: item[1])
    return {"max_depth": depth}, trees, float(best)


def paired_validation(validation: pd.DataFrame, predictions: pd.DataFrame) -> list[dict]:
    merged = validation[["ticker", "date", data.TARGET]].merge(predictions, on=["ticker", "date"])
    daily = {
        name: evaluate.daily_auc(merged["date"], merged[data.TARGET].to_numpy(), merged[name])
        for name in {n for pair in PAIRS for n in pair}
    }
    rows = []
    for a, b in PAIRS:
        low, high = evaluate.mean_auc_interval(daily[a], daily[b])
        rows.append(
            {
                "kind": "paired_validation",
                "model": f"{a} minus {b}",
                "value": float((daily[a] - daily[b]).mean()),
                "low": low,
                "high": high,
            }
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/interim"))
    args = parser.parse_args()

    train = data.load(args.data_dir, *data.PERIODS["train"])
    later = data.load(args.data_dir, data.PERIODS["validation"][0], data.PERIODS["test"][1])
    fitting = data.training_rows(train, data.PERIODS["validation"][0])
    validation = data.check_rows(later, *data.PERIODS["validation"])
    test = data.check_rows(later, *data.PERIODS["test"])
    predictions = pd.read_parquet(args.data_dir / "predictions.parquet")
    metrics = pd.read_csv(args.data_dir / "model_metrics.csv")
    rows = paired_validation(validation, predictions)

    for name, spec in MODELS.items():
        if name == "base_rate":
            continue
        params = ast.literal_eval(metrics.loc[metrics["model"] == name, "params"].iloc[0])
        model = fit(spec, params, fitting)
        fold = metrics.loc[metrics["model"] == name, "fold_daily_auc"].iloc[0]
        values = {
            "training": mean_auc(fitting, predict(model, spec, fitting)),
            "fold": float(fold),
            "validation": mean_auc(validation, predict(model, spec, validation)),
            "test": mean_auc(test, predict(model, spec, test)),
        }
        rows += [{"kind": k, "model": name, "value": v} for k, v in values.items()]
        print(name, {k: round(v, 4) for k, v in values.items()}, flush=True)

    params, trees, fold_auc = tune_regularised(train)
    model = regularised(**params).fit(
        fitting[sets.FEATURES].to_numpy(), fitting[data.TARGET].to_numpy(dtype=int)
    )

    def auc_of(frame: pd.DataFrame) -> float:
        p = model.predict_proba(frame[sets.FEATURES].to_numpy(), iteration_range=(0, trees))[:, 1]
        return mean_auc(frame, p)

    values = {
        "training": auc_of(fitting),
        "fold": fold_auc,
        "validation": auc_of(validation),
        "test": auc_of(test),
    }
    rows += [{"kind": k, "model": "xgboost_regularised", "value": v} for k, v in values.items()]
    print("xgboost_regularised", params, trees, {k: round(v, 4) for k, v in values.items()})
    out = pd.DataFrame(rows)
    out["params"] = ""
    out.loc[out["model"] == "xgboost_regularised", "params"] = f"{params}, trees {trees}"
    out.to_csv("outputs/model_diagnostics.csv", index=False)
    print(out[out.kind == "paired_validation"].to_string())


if __name__ == "__main__":
    main()
