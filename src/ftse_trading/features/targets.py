"""Targets, kept apart from the features so that a label cannot become a feature.

The horizon counts trading days of the FTSE All-Share. The main target compares price with price.
The total return is kept for simulations.
"""

import numpy as np
import pandas as pd

HORIZON = 20
STALE_DAYS = 5  # the end price may be at most this many calendar days old

TO_PREDICT = {
    "target_beat_ftas_20d": "1 if the 20-day price return beats the FTSE All-Share price return",
    "fwd_excess_return_20d": "20-day price return minus the FTSE All-Share price return",
}
OTHER_COLUMNS = {
    "fwd_price_return_20d": "Price return over the next 20 trading days",
    "fwd_total_return_20d": "Total return over the next 20 trading days, for simulations",
    "fwd_min_total_return_20d": (
        "Worst dividend-adjusted close over the next 20 trading days against today's, for tail risk"
    ),
    "ftas_fwd_return_20d": "FTSE All-Share price return over the same days",
    "label_end_date": "Trading day on which the label becomes known",
}


def targets(prices: pd.DataFrame, ftas: pd.DataFrame, horizon: int = HORIZON) -> pd.DataFrame:
    """Labels for one stock. Rows within `horizon` trading days of the end have empty labels."""
    stock = prices.sort_values("date").reset_index(drop=True)
    index = ftas.sort_values("date")
    calendar = pd.to_datetime(index["date"]).reset_index(drop=True)
    level = index["close"].reset_index(drop=True)
    dates = pd.to_datetime(stock["date"])

    position = np.searchsorted(calendar.to_numpy(), dates.to_numpy(), side="right") - 1
    ahead = position + horizon
    known = (position >= 0) & (ahead < len(calendar))
    end = pd.Series(pd.NaT, index=stock.index, dtype="datetime64[ns]")
    end[known] = calendar.to_numpy()[ahead[known]]

    # The stock's last row on or before the end date, if it is recent enough.
    last = np.searchsorted(dates.to_numpy(), end.to_numpy(), side="right") - 1
    last = np.clip(last, 0, len(stock) - 1)
    usable = known & ((end - dates.iloc[last].reset_index(drop=True)).dt.days <= STALE_DAYS)

    def forward(column: str) -> pd.Series:
        values = stock[column].to_numpy(dtype=float)
        return pd.Series(np.where(usable, values[last] / values - 1, np.nan))

    # The worst dividend-adjusted close after today, up to the end date (closes, never intraday).
    adjusted = stock["adj_close"].to_numpy(dtype=float)
    worst = np.full(len(stock), np.inf)
    rows = np.arange(len(stock))
    for step in range(1, int((last - rows)[usable].max(initial=0)) + 1):
        inside = usable & (rows + step <= last)
        later = adjusted[np.clip(rows + step, 0, len(stock) - 1)]
        worst = np.where(inside, np.minimum(worst, later), worst)
    minimum = pd.Series(np.where(usable & np.isfinite(worst), worst / adjusted - 1, np.nan))

    # No label for a price on a day the index did not trade: there is no matching start level.
    usable = usable & (calendar.to_numpy()[np.clip(position, 0, None)] == dates.to_numpy())

    out = stock[["ticker", "date"]].copy()
    out["fwd_price_return_20d"] = forward("close")
    out["fwd_total_return_20d"] = forward("adj_close")
    start_level = level.to_numpy()[np.clip(position, 0, None)]
    end_level = level.to_numpy()[np.clip(ahead, 0, len(calendar) - 1)]
    out["fwd_min_total_return_20d"] = minimum.where(pd.Series(usable))
    out["ftas_fwd_return_20d"] = np.where(usable, end_level / start_level - 1, np.nan)
    out["fwd_excess_return_20d"] = out["fwd_price_return_20d"] - out["ftas_fwd_return_20d"]
    beat = (out["fwd_excess_return_20d"] > 0).astype(float)
    out["target_beat_ftas_20d"] = beat.where(out["fwd_excess_return_20d"].notna())
    out["label_end_date"] = end.where(pd.Series(usable)).dt.date
    return out
