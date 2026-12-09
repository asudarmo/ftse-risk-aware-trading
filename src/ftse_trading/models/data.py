"""Periods, folds and the modelling table. The periods are the gate 2 decision."""

from pathlib import Path

import pandas as pd

from ftse_trading.features import build, macro, sets

PERIODS = {
    "train": ("2005-01-01", "2016-12-31"),
    "validation": ("2017-02-01", "2021-12-31"),
    "test": ("2022-02-01", "2100-01-01"),
}
FOLD_YEARS = [2012, 2013, 2014, 2015, 2016]  # expanding-window checks inside train
EVERY = 5  # fit on every fifth trading date, because neighbouring 20-day labels overlap
TARGET = "target_beat_ftas_20d"
EXCESS = "fwd_excess_return_20d"
WORST = "fwd_min_total_return_20d"  # for the tail-risk model
COLUMNS = ["ticker", "date", TARGET, EXCESS, WORST, "label_end_date", *sets.FEATURES]

MACRO_FEATURES = [
    *macro.NUMERIC,
    *sets.REGIME_DUMMIES,
    *sets.SECTOR_RATE,
    *sets.GILT_RATE,
]
NO_MACRO = [c for c in sets.FEATURES if c not in set(MACRO_FEATURES)]


def load(data_dir: Path, start: str, end: str) -> pd.DataFrame:
    """Assembled features and labels from the saved parquet, one calendar year at a time."""
    macro_rows = pd.read_parquet(data_dir / "features_macro.parquet")
    labels = pd.read_parquet(data_dir / "targets.parquet")
    first, last = pd.Timestamp(start), min(pd.Timestamp(end), pd.Timestamp("2035-12-31"))
    parts = []
    for year in range(first.year, last.year + 1):
        low = max(first, pd.Timestamp(year, 1, 1)).date()
        high = min(last, pd.Timestamp(year, 12, 31)).date()
        rows = pd.read_parquet(
            data_dir / "features_stock.parquet",
            filters=[("date", ">=", low), ("date", "<=", high)],
        )
        if rows.empty:
            continue
        joined = build.assemble(rows, macro_rows, labels[labels["ticker"].isin(rows["ticker"])])
        parts.append(joined[COLUMNS].astype(dict.fromkeys(sets.FEATURES, "float32")))
    out = pd.concat(parts, ignore_index=True)
    out["date"] = pd.to_datetime(out["date"])
    out["label_end_date"] = pd.to_datetime(out["label_end_date"])
    return out


def training_rows(frame: pd.DataFrame, before: str, every: int = EVERY) -> pd.DataFrame:
    """Rows usable to fit a model that predicts from `before` onwards.

    A row is used only if its label was already known: the 20 days it looks ahead end before
    `before`. This leaves the 20-trading-day gap between fitting and prediction.
    """
    cutoff = pd.Timestamp(before)
    known = frame[TARGET].notna() & (frame["date"] < cutoff) & (frame["label_end_date"] < cutoff)
    rows = frame[known]
    dates = rows["date"].drop_duplicates().sort_values()
    return rows[rows["date"].isin(dates.iloc[::every])]


def check_rows(frame: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    """Labelled rows of one period."""
    return frame[frame["date"].between(start, end) & frame[TARGET].notna()]


def folds(frame: pd.DataFrame, years: list[int] = FOLD_YEARS):
    """Expanding window: fit on everything known before year N, check year N."""
    for year in years:
        yield (
            training_rows(frame, f"{year}-01-01"),
            check_rows(frame, f"{year}-01-01", f"{year}-12-31"),
        )
