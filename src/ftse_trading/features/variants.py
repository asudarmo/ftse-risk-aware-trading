"""Feature variants tried in M6, all chosen on validation only.

- Ranks: each stock feature as a percentile within its date, next to the raw feature.
- Macro changes: each macro level replaced by its 3 and 6 month changes and its position within the
  trailing 3-year range.

Both are computed when the training table is assembled, so they add nothing to the feature tables.
Macro columns are computed along the daily table of publication dates, so a row only uses values
public on or before that date.
"""

import numpy as np
import pandas as pd

from ftse_trading.features import sets, stock

MACRO_LEVELS = [
    "bank_rate",
    "sonia",
    "gilt_2y",
    "gilt_10y",
    "us_dgs2",
    "us_dgs10",
    "cpi_annual",
    "vix_level",
    "gilt_slope_2s10s",
    "us_slope_2s10s",
    "uk_us_10y_spread",
    "sonia_minus_bank_rate",
    "gilt_2y_minus_bank_rate",
    "real_bank_rate",
    "real_gilt_2y",
    "real_gilt_10y",
]
THREE_MONTHS, SIX_MONTHS, THREE_YEARS = 63, 126, 756  # rows of the daily macro table
RANKED = list(stock.NUMERIC)
RANK_COLUMNS = [f"rk_{c}" for c in RANKED]
MACRO_NEW = [f"{c}_{s}" for c in MACRO_LEVELS for s in ("chg_3m", "chg_6m", "pos_3y")]
MACRO_FEATURES_BASE = sets.FEATURES  # the M4 features, with raw macro levels


def macro_changes(macro_rows: pd.DataFrame) -> pd.DataFrame:
    """Add 3 and 6 month changes and 3-year range position for each macro level."""
    out = macro_rows.sort_values("published_date").reset_index(drop=True)
    new = {}
    for column in MACRO_LEVELS:
        level = out[column].astype(float)
        new[f"{column}_chg_3m"] = level - level.shift(THREE_MONTHS)
        new[f"{column}_chg_6m"] = level - level.shift(SIX_MONTHS)
        low = level.rolling(THREE_YEARS, min_periods=THREE_MONTHS).min()
        high = level.rolling(THREE_YEARS, min_periods=THREE_MONTHS).max()
        span = (high - low).replace(0.0, np.nan)
        new[f"{column}_pos_3y"] = (level - low) / span
    return pd.concat([out, pd.DataFrame(new)], axis=1)


def add_ranks(frame: pd.DataFrame, columns: list[str] = RANKED) -> pd.DataFrame:
    """Percentile of each feature among the stocks on the same date (empty stays empty)."""
    ranks = frame.groupby("date")[columns].rank(pct=True).astype("float32")
    ranks.columns = [f"rk_{c}" for c in columns]
    return pd.concat([frame, ranks], axis=1)


def feature_set(name: str) -> list[str]:
    """Columns of a named variant. Raw macro levels and raw stock features go when replaced."""
    macro_levels = [c for c in MACRO_LEVELS if c in sets.FEATURES]
    if name == "raw":
        return list(sets.FEATURES)
    if name == "ranked":
        return [c for c in sets.FEATURES if c not in RANKED] + RANK_COLUMNS
    if name == "ranked_macro_changes":
        base = [c for c in sets.FEATURES if c not in RANKED and c not in macro_levels]
        return base + RANK_COLUMNS + MACRO_NEW
    raise ValueError(name)
