"""Gold tables built from silver prices. Pandas only, shared by the local run and the pipeline."""

import pandas as pd

INDEX_TICKERS = ["^FTAS", "^FTSE", "^FTMC"]
# S&P 500, VIX, Brent, gold and sterling. Treated as known one trading day later.
US_TICKERS = ["^GSPC", "^VIX", "BZ=F", "GC=F", "GBPUSD=X"]


def stock_days(frame: pd.DataFrame) -> pd.DataFrame:
    """One stock's silver prices plus the daily total return from adjusted prices."""
    out = frame.sort_values("date").reset_index(drop=True).copy()
    out["return_1d"] = out["adj_close"] / out["adj_close"].shift() - 1
    return out


def market_days(frame: pd.DataFrame, lagged: bool) -> pd.DataFrame:
    """One index or market ticker. US markets close after London, so they are public a day later."""
    out = stock_days(frame)
    dates = pd.to_datetime(out["date"])
    out["published_date"] = (dates + pd.offsets.BDay(1) if lagged else dates).dt.date
    return out
