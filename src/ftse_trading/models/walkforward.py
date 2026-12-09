"""Fixed and walk-forward predictions, and the validation-only choices behind them.

`uv run python -m ftse_trading.models.walkforward` does four things.

1. Compares feature variants (raw, ranks, ranks with macro changes) on validation for the random
   forest, fitted once on train. A variant replaces raw only if its paired validation daily
   AUC gain over raw has an interval above zero.
2. Compares expanding and 8-year rolling windows on validation years, refitting yearly. Rolling is
   chosen only if clearly better.
3. Writes predictions for 2017 onwards: fixed (fitted once on train) and walk-forward (refitted each
   year on labels known before the year starts) for the one-signal baseline, the random forest and
   the tail-risk model.
4. Writes outputs/walkforward_selection.csv (metrics only) and data/interim/walkforward.parquet
   (private).
"""

import argparse
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from ftse_trading.features import variants
from ftse_trading.models import data, evaluate
from ftse_trading.models.estimators import MODELS, Spec
from ftse_trading.models.train import fit, predict
from ftse_trading.risk import tail

RF_PARAMS = {"max_depth": 5, "min_samples_leaf": 200}  # chosen on the training folds in M4
ROLLING_YEARS = 8
FIRST_YEAR = 2017
VALIDATION_YEARS = [2017, 2018, 2019, 2020, 2021]
TAIL_PARAMS = {"C": 0.0001, "alpha": 1.0}  # chosen on the training folds in M5
KEEP = ["ticker", "date", data.TARGET, data.EXCESS, data.WORST, "label_end_date"]
TAIL_COLUMNS = data.NO_MACRO  # the macro features did not clearly help the tail model (M5, M6)


def fit_dates(data_dir: Path) -> set:
    dates = pd.read_parquet(data_dir / "targets.parquet", columns=["date"])["date"]
    return set(sorted(dates.drop_duplicates())[:: data.EVERY])


def load_pool(data_dir: Path, extra: list[str]) -> pd.DataFrame:
    """Rows on every fifth date from the first day, for fitting."""
    return data.load(data_dir, data.PERIODS["train"][0], "2100-01-01", extra, fit_dates(data_dir))


def fitting_rows(pool: pd.DataFrame, mode: str, year: int) -> pd.DataFrame:
    """Rows whose label ended before the cut-off. Fixed models stop at the validation start."""
    cutoff = data.PERIODS["validation"][0] if mode == "fixed" else f"{year}-01-01"
    rows = data.training_rows(pool, cutoff, every=1)
    if mode == "rolling":
        rows = rows[rows["date"] >= pd.Timestamp(year - ROLLING_YEARS, 1, 1)]
    return rows


def years_to_predict(data_dir: Path) -> list[int]:
    last = pd.read_parquet(data_dir / "targets.parquet", columns=["date"])["date"].max().year
    return list(range(FIRST_YEAR, last + 1))


def run_mode(
    data_dir: Path,
    pool: pd.DataFrame,
    models: dict[str, tuple[Spec, dict]],
    mode: str,
    years: list[int],
    extra: list[str],
) -> pd.DataFrame:
    """Predictions by year. A fixed model is fitted once and the others each year."""
    fitted, parts = {}, []
    for year in years:
        if mode == "fixed" and fitted:
            pass
        else:
            rows = fitting_rows(pool, mode, year)
            fitted = {name: fit(spec, params, rows) for name, (spec, params) in models.items()}
        later = data.load(data_dir, f"{year}-01-01", f"{year}-12-31", extra)
        out = later[KEEP].copy()
        for name, (spec, _) in models.items():
            out[name] = predict(fitted[name], spec, later)
        parts.append(out)
        del later
    return pd.concat(parts, ignore_index=True)


def run_tail(
    data_dir: Path, pool: pd.DataFrame, mode: str, years: list[int], extra: list[str]
) -> pd.DataFrame:
    """Tail-risk probability and expected loss by year, fixed or refitted like `run_mode`."""
    fitted, parts = None, []
    for year in years:
        if mode != "fixed" or fitted is None:
            rows = fitting_rows(pool, mode, year)
            fitted = tail.TailModel(TAIL_COLUMNS, **TAIL_PARAMS).fit(rows)
        later = data.load(data_dir, f"{year}-01-01", f"{year}-12-31", extra)
        out = later[["ticker", "date"]].copy()
        out["probability"] = fitted.frequency(later)
        out["expected_loss"] = out["probability"] * (tail.THRESHOLD + fitted.excess(later))
        parts.append(out)
        del later
    return pd.concat(parts, ignore_index=True)


def validation_rows(frame: pd.DataFrame) -> pd.DataFrame:
    return data.check_rows(frame, *data.PERIODS["validation"])


def daily(frame: pd.DataFrame, column: str) -> pd.Series:
    rows = validation_rows(frame)
    return evaluate.daily_auc(rows["date"], rows[data.TARGET].to_numpy(), rows[column].to_numpy())


def forest_spec(columns: list[str]) -> Spec:
    return replace(MODELS["random_forest"], columns=columns)


def choose_variant(data_dir: Path) -> tuple[str, list[dict]]:
    """The variant with a clearly better validation daily AUC than raw, else raw."""
    scores, rows = {}, []
    for name in ["raw", "ranked", "ranked_macro_changes"]:
        columns = variants.feature_set(name)
        extra = [c for c in columns if c in variants.RANK_COLUMNS or c in variants.MACRO_NEW]
        pool = load_pool(data_dir, extra)
        models = {"random_forest": (forest_spec(columns), RF_PARAMS)}
        pool = pool[pool["date"] < pd.Timestamp(data.PERIODS["validation"][0])]
        result = run_mode(data_dir, pool, models, "fixed", VALIDATION_YEARS, extra)
        scores[name] = daily(result, "random_forest")
        print(name, round(float(scores[name].mean()), 4), flush=True)
        del pool, result
    chosen = "raw"
    for name in ["ranked", "ranked_macro_changes"]:
        low, high = evaluate.mean_auc_interval(scores[name], scores["raw"])
        gain = float((scores[name] - scores["raw"].reindex(scores[name].index)).mean())
        rows.append(
            {
                "step": "variant",
                "choice": name,
                "value": float(scores[name].mean()),
                "gain_over_raw": gain,
                "low": low,
                "high": high,
            }
        )
        if low > 0 and scores[name].mean() > scores[chosen].mean():
            chosen = name
    rows.insert(0, {"step": "variant", "choice": "raw", "value": float(scores["raw"].mean())})
    return chosen, rows


def choose_window(data_dir: Path, variant: str) -> tuple[str, list[dict]]:
    columns = variants.feature_set(variant)
    extra = [c for c in columns if c in variants.RANK_COLUMNS or c in variants.MACRO_NEW]
    pool = load_pool(data_dir, extra)
    models = {"random_forest": (forest_spec(columns), RF_PARAMS)}
    scores = {}
    for mode in ["expanding", "rolling"]:
        result = run_mode(data_dir, pool, models, mode, VALIDATION_YEARS, extra)
        scores[mode] = daily(result, "random_forest")
        print(mode, round(float(scores[mode].mean()), 4), flush=True)
    low, high = evaluate.mean_auc_interval(scores["rolling"], scores["expanding"])
    gain = float((scores["rolling"] - scores["expanding"].reindex(scores["rolling"].index)).mean())
    chosen = "rolling" if low > 0 else "expanding"
    rows = [{"step": "window", "choice": m, "value": float(s.mean())} for m, s in scores.items()]
    rows.append(
        {
            "step": "window",
            "choice": "rolling minus expanding",
            "value": gain,
            "low": low,
            "high": high,
        }
    )
    return chosen, rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/interim"))
    args = parser.parse_args()
    data_dir = args.data_dir

    variant, rows = choose_variant(data_dir)
    window, more = choose_window(data_dir, variant)
    rows += more
    rows.append({"step": "chosen", "choice": f"{variant}, {window}", "value": np.nan})
    print("chosen:", variant, window, flush=True)

    columns = variants.feature_set(variant)
    extra = [c for c in columns if c in variants.RANK_COLUMNS or c in variants.MACRO_NEW]
    pool = load_pool(data_dir, sorted({*extra, *TAIL_COLUMNS}))
    years = years_to_predict(data_dir)
    models = {
        "baseline": (MODELS["one_signal"], {}),
        "random_forest": (forest_spec(columns), RF_PARAMS),
    }
    out = None
    for mode in ["fixed", window]:
        label = "fixed" if mode == "fixed" else "walkforward"
        part = run_mode(data_dir, pool, models, mode, years, extra)
        part = part.rename(columns={m: f"{m}_{label}" for m in models})
        risk = run_tail(data_dir, pool, mode, years, extra).rename(
            columns={
                "probability": f"probability_{label}",
                "expected_loss": f"expected_loss_{label}",
            }
        )
        part = part.merge(risk, on=["ticker", "date"])
        keys = ["ticker", "date"]
        out = part if out is None else out.merge(part[[*keys, *part.columns[len(KEEP) :]]], on=keys)
        print(label, "done", flush=True)
    out.to_parquet(data_dir / "walkforward.parquet", index=False)
    pd.DataFrame(rows).to_csv("outputs/walkforward_selection.csv", index=False)
    print(pd.DataFrame(rows).round(4).to_string())


if __name__ == "__main__":
    main()
