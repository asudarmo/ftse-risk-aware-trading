"""Fit, check and report the tail-risk model.

`uv run python -m ftse_trading.risk.report` reads the feature parquet in data/interim/ and writes
outputs/tail_risk_summary.csv and outputs/tail_risk_calibration.csv (ratios and shares only,
publishable) and data/interim/tail_predictions.parquet (private).
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import log_loss

from ftse_trading.features import sets, variants
from ftse_trading.models import data, evaluate
from ftse_trading.models.walkforward import fit_dates
from ftse_trading.risk import tail

VARIANTS = {
    "with_macro": sets.FEATURES,
    "without_macro": data.NO_MACRO,
    "macro_changes": [*data.NO_MACRO, *variants.MACRO_NEW],
    "volatility_20d": ["vol_20d"],
    "volatility_60d": ["vol_60d"],
}
ONE_FEATURE = {"volatility_20d", "volatility_60d"}
FULL = "without_macro"
SECTOR_COLUMNS = list(sets.SECTOR_DUMMIES)
PARAMS = {"C": 0.0001, "alpha": 1.0}  # chosen on the training folds in M5, not retuned
BASELINE_PARAMS = {"C": 1.0, "alpha": 1.0}


def ratio(actual: float, expected: float) -> float:
    return float(actual / expected) if expected > 0 else float("nan")


def summarise(rows: pd.DataFrame, p: np.ndarray, expected: np.ndarray, base: float) -> dict:
    """Overall checks: frequency A/E, log loss against the base rate, daily AUC, loss A/E."""
    auc = evaluate.daily_auc(rows["date"], rows["event"].to_numpy(), p)
    low, high = evaluate.mean_auc_interval(auc)
    hit = rows["event"].to_numpy() == 1
    predicted_excess = expected[hit] / np.maximum(p[hit], 1e-12) - tail.THRESHOLD
    return {
        "rows": len(rows),
        "event_share": float(rows["event"].mean()),
        "mean_probability": float(p.mean()),
        "ae_frequency": ratio(rows["event"].mean(), p.mean()),
        "ae_loss": ratio(rows["loss"].mean(), expected.mean()),
        "ae_excess_given_event": ratio(rows["excess"][hit].mean(), predicted_excess.mean()),
        "log_loss": float(log_loss(rows["event"], p, labels=[0, 1])),
        "base_rate_log_loss": float(
            log_loss(rows["event"], np.full(len(rows), base), labels=[0, 1])
        ),
        "daily_auc": float(auc.mean()),
        "daily_auc_low": low,
        "daily_auc_high": high,
    }


def calibration(rows: pd.DataFrame, p: np.ndarray, expected: np.ndarray) -> pd.DataFrame:
    """Actual against expected by decile of probability, by year and by sector."""
    frame = rows[["date", "event", "loss"]].assign(
        p=p,
        expected=expected,
        decile=pd.qcut(pd.Series(p, index=rows.index).rank(method="first"), 10, labels=False) + 1,
        year=rows["date"].dt.year,
        sector=rows["sector"],
    )
    parts = []
    for by in ["decile", "year", "sector"]:
        grouped = frame.groupby(by)[["event", "p", "loss", "expected"]].mean()
        grouped["rows"] = frame.groupby(by).size()
        grouped["ae_frequency"] = grouped["event"] / grouped["p"]
        grouped["ae_loss"] = grouped["loss"] / grouped["expected"]
        out = grouped[["rows", "ae_frequency", "ae_loss"]].reset_index(names="group")
        out.insert(0, "by", by)
        parts.append(out)
    return pd.concat(parts, ignore_index=True)


def recalibrated(later: pd.DataFrame, p: np.ndarray, start: str, end: str) -> np.ndarray:
    """Probabilities for [start, end] with the intercept shifted on the year before each year.

    The shift uses only rows whose labels ended before the year began. The first year has no earlier
    predictions outside the fitting rows, so it keeps its probabilities.
    """
    out = p.copy()
    dates = later["date"]
    for year in sorted(dates[dates.between(start, end)].dt.year.unique()):
        begin = pd.Timestamp(year, 1, 1)
        past = later[(later["date"].dt.year == year - 1) & (later["label_end_date"] < begin)]
        past = tail.labelled(past)
        if past.empty:
            continue
        shift = tail.shift_intercept(p[later.index.get_indexer(past.index)], past["event"].mean())
        now = (dates.dt.year == year).to_numpy()
        out[now] = tail.apply_shift(p[now], shift)
    return out


def sector_of(rows: pd.DataFrame) -> pd.Series:
    return rows[SECTOR_COLUMNS].idxmax(axis=1).str.removeprefix("sector_")


def fit_variants(data_dir: Path) -> tuple[dict, float]:
    """Each variant fitted once on the train period, on every fifth date."""
    extra = variants.MACRO_NEW
    train_end = data.PERIODS["train"][1]
    pool = data.load(data_dir, data.PERIODS["train"][0], train_end, extra, fit_dates(data_dir))
    fitting = data.training_rows(pool, data.PERIODS["validation"][0], every=1)
    base = float(tail.labelled(fitting)["event"].mean())
    models = {}
    for name, columns in VARIANTS.items():
        params = BASELINE_PARAMS if name in ONE_FEATURE else PARAMS
        models[name] = tail.TailModel(columns, **params).fit(fitting)
        print("fitted", name, flush=True)
    return models, base


def predict_years(data_dir: Path, models: dict) -> pd.DataFrame:
    """One row per stock-day from the validation start, with probabilities and expected losses."""
    parts = []
    first = int(data.PERIODS["validation"][0][:4])
    last = pd.read_parquet(data_dir / "targets.parquet", columns=["date"])["date"].max().year
    for year in range(first, last + 1):
        later = data.load(data_dir, f"{year}-01-01", f"{year}-12-31", variants.MACRO_NEW)
        out = later[["ticker", "date", "label_end_date", data.WORST]].copy()
        out["sector"] = sector_of(later)
        for name, model in models.items():
            p = model.frequency(later)
            out[f"p_{name}"] = p
            out[f"el_{name}"] = p * (tail.THRESHOLD + model.excess(later))
        parts.append(out)
        del later
    return pd.concat(parts, ignore_index=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/interim"))
    args = parser.parse_args()

    models, base = fit_variants(args.data_dir)
    table = predict_years(args.data_dir, models)
    summary, tables, daily = [], [], {}
    for name in VARIANTS:
        p, expected = table[f"p_{name}"].to_numpy(), table[f"el_{name}"].to_numpy()
        shifted = recalibrated(table, p, data.PERIODS["validation"][0], data.PERIODS["test"][1])
        for period, (start, end) in data.PERIODS.items():
            if period == "train":
                continue
            mask = table["date"].between(start, end) & table[data.WORST].notna()
            rows = tail.labelled(table[mask])
            at = table.index.get_indexer(rows.index)
            row = {"variant": name, "period": period}
            row.update(summarise(rows, p[at], expected[at], base))
            layer = expected[at] * shifted[at] / np.maximum(p[at], 1e-12)
            row["ae_frequency_recalibrated"] = ratio(rows["event"].mean(), shifted[at].mean())
            row["ae_loss_recalibrated"] = ratio(rows["loss"].mean(), layer.mean())
            auc = evaluate.daily_auc(rows["date"], rows["event"].to_numpy(), p[at])
            daily[(name, period)] = auc
            summary.append(row)
            frame = calibration(rows.assign(sector=table["sector"][mask]), p[at], expected[at])
            frame.insert(0, "period", period)
            frame.insert(0, "variant", name)
            tables.append(frame)
    out = pd.DataFrame(summary)
    for reference in ["volatility_20d", "volatility_60d", "without_macro"]:
        for i, row in out.iterrows():
            mine, other = daily[(row["variant"], row["period"])], daily[(reference, row["period"])]
            low, high = evaluate.mean_auc_interval(mine, other)
            gain = float((mine - other.reindex(mine.index)).mean())
            out.loc[i, [f"auc_gain_over_{reference}", f"low_{reference}", f"high_{reference}"]] = [
                gain,
                low,
                high,
            ]
    out.to_csv("outputs/tail_risk_summary.csv", index=False)
    pd.concat(tables).to_csv("outputs/tail_risk_calibration.csv", index=False)
    table.drop(columns=[data.WORST, "label_end_date"]).to_parquet(
        args.data_dir / "tail_predictions.parquet", index=False
    )
    pd.set_option("display.width", 250)
    print(out.drop(columns=["rows", "daily_auc_low", "daily_auc_high"]).round(3).to_string())


if __name__ == "__main__":
    main()
