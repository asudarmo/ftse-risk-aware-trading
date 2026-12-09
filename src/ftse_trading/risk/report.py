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

from ftse_trading.features import sets
from ftse_trading.models import data, evaluate
from ftse_trading.risk import tail

VARIANTS = {"with_macro": sets.FEATURES, "without_macro": data.NO_MACRO}
SECTOR_COLUMNS = list(sets.SECTOR_DUMMIES)


def ratio(actual: float, expected: float) -> float:
    return float(actual / expected) if expected > 0 else float("nan")


def sector_of(rows: pd.DataFrame) -> pd.Series:
    return rows[SECTOR_COLUMNS].idxmax(axis=1).str.removeprefix("sector_")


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
        sector=sector_of(rows),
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/interim"))
    args = parser.parse_args()

    train = data.load(args.data_dir, *data.PERIODS["train"])
    later = data.load(args.data_dir, data.PERIODS["validation"][0], data.PERIODS["test"][1])
    fitting = data.training_rows(train, data.PERIODS["validation"][0])
    base = float(tail.labelled(fitting)["event"].mean())
    later = later.reset_index(drop=True)
    summary, tables = [], []
    predictions = later[["ticker", "date"]].copy()

    for name, columns in VARIANTS.items():
        C, alpha = tail.tune(train, columns, data.FOLD_YEARS)
        model = tail.TailModel(columns, C, alpha).fit(fitting)
        p = model.frequency(later)
        expected = p * (tail.THRESHOLD + model.excess(later))
        predictions[f"probability_{name}"] = p
        predictions[f"expected_loss_{name}"] = expected
        print(f"{name}: C={C}, alpha={alpha}", flush=True)
        shifted = recalibrated(later, p, data.PERIODS["validation"][0], data.PERIODS["test"][1])
        for period, (start, end) in data.PERIODS.items():
            if period == "train":
                continue
            mask = later["date"].between(start, end) & later[data.WORST].notna()
            rows = tail.labelled(later[mask])
            at = later.index.get_indexer(rows.index)
            row = {"variant": name, "period": period, "C": C, "alpha": alpha}
            row.update(summarise(rows, p[at], expected[at], base))
            layer = expected[at] * shifted[at] / np.maximum(p[at], 1e-12)
            row["ae_frequency_recalibrated"] = ratio(rows["event"].mean(), shifted[at].mean())
            row["ae_loss_recalibrated"] = ratio(rows["loss"].mean(), layer.mean())
            summary.append(row)
            table = calibration(rows, p[at], expected[at])
            table.insert(0, "period", period)
            table.insert(0, "variant", name)
            tables.append(table)
    out = pd.DataFrame(summary)
    out.to_csv("outputs/tail_risk_summary.csv", index=False)
    pd.concat(tables).to_csv("outputs/tail_risk_calibration.csv", index=False)
    predictions.to_parquet(args.data_dir / "tail_predictions.parquet", index=False)
    pd.set_option("display.width", 250)
    print(out.drop(columns=["rows"]).round(3).to_string())


if __name__ == "__main__":
    main()
