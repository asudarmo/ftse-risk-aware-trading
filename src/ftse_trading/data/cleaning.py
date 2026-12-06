"""Silver rules for daily prices. Pandas only, so the same code runs locally and in the pipeline.

Rules, applied to one ticker at a time, in this order:

1. Rows with no price or a price of zero or less are dropped.
2. Stocks only: leading placeholder rows are dropped, meaning no volume and one price all day. Rows
   with a price range are kept even without volume, because Yahoo is missing volume for some years.
3. Stocks only: rows before a listing break are dropped. A listing break is a rise of 20 times or
   more that is not a unit switch, or a 100 times move across a gap of more than 60 days.
4. A 100 times switch between pence and pounds is repaired, using the latest stretch of at least 20
   rows as the correct unit.
"""

import numpy as np
import pandas as pd

PRICE_COLUMNS = ["open", "high", "low", "close", "adj_close"]
LISTING_BREAK_RATIO = 20.0
LISTING_GAP_DAYS = 60
MIN_REFERENCE_ROWS = 20


def is_unit_switch(ratio: pd.Series, factor: float = 100.0, tolerance: float = 0.5) -> pd.Series:
    """True where a day-on-day ratio is close to `factor` or to 1 / `factor`."""
    return ((ratio / factor - 1).abs() <= tolerance) | ((ratio * factor - 1).abs() <= tolerance)


def find_unit_jumps(close: pd.Series) -> pd.Series:
    """Day-on-day price ratios that look like a pence and pounds mix-up."""
    ratio = close.dropna() / close.dropna().shift()
    return ratio[is_unit_switch(ratio)]


def _unit_scales(close: np.ndarray) -> np.ndarray:
    """The multiplier (1, 100 or 0.01) that puts each row in the reference unit."""
    scales = np.ones(len(close))
    ratio = pd.Series(close) / pd.Series(close).shift()
    starts = [0, *np.flatnonzero(is_unit_switch(ratio).to_numpy())]
    segments = list(zip(starts, [*starts[1:], len(close)]))
    long_enough = [i for i, (a, b) in enumerate(segments) if b - a >= MIN_REFERENCE_ROWS]
    reference = long_enough[-1] if long_enough else len(segments) - 1

    def best(raw: float, target: float) -> float:
        return min((1.0, 100.0, 0.01), key=lambda s: abs(np.log(target / (raw * s))))

    for i in range(reference - 1, -1, -1):
        a, b = segments[i]
        scales[a:b] = best(close[b - 1], close[b] * scales[b])
    for i in range(reference + 1, len(segments)):
        a, b = segments[i]
        scales[a:b] = best(close[a], close[a - 1] * scales[a - 1])
    return scales


def check_prices(frame: pd.DataFrame, is_stock: bool = True) -> pd.DataFrame:
    """Return every input row with `status` (ok, repaired, dropped), `reason` and `raw_close`.

    Repaired rows have their prices rescaled. Dropped rows are unchanged. Input is one ticker with
    columns date, open, high, low, close, adj_close and volume.
    """
    out = frame.sort_values("date").reset_index(drop=True).copy()
    out["raw_close"] = out["close"]
    out["status"] = "ok"
    out["reason"] = ""

    def drop(mask: pd.Series, reason: str) -> None:
        mask = mask & (out["status"] != "dropped")
        out.loc[mask, "status"] = "dropped"
        out.loc[mask, "reason"] = reason

    drop(~(out["close"] > 0), "no_positive_price")

    if is_stock:
        real = ((out["volume"] > 0) | (out["high"] != out["low"])) & (out["status"] == "ok")
        if real.any():
            drop(out.index.to_series() < real.idxmax(), "placeholder_before_first_trade")

        kept = out.index[out["status"] == "ok"]
        close = out.loc[kept, "close"]
        ratio = close / close.shift()
        gap = pd.to_datetime(out.loc[kept, "date"]).diff().dt.days
        breaks = ((ratio >= LISTING_BREAK_RATIO) & ~is_unit_switch(ratio)) | (
            is_unit_switch(ratio) & (gap > LISTING_GAP_DAYS)
        )
        if breaks.any():
            drop(out.index.to_series() < breaks[breaks].index[-1], "before_listing_break")

    kept = out.index[out["status"] == "ok"]
    if len(kept) > 1:
        scales = _unit_scales(out.loc[kept, "close"].to_numpy(dtype=float))
        repaired = kept[scales != 1]
        for column in PRICE_COLUMNS:
            out.loc[kept, column] = out.loc[kept, column].to_numpy(dtype=float) * scales
        out.loc[repaired, "status"] = "repaired"
        out.loc[repaired, "reason"] = "unit_100x"
    return out
