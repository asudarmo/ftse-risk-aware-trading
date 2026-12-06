"""Gold tables built from silver prices. Pandas only, shared by the local run and the pipeline."""

import pandas as pd

INDEX_TICKERS = ["^FTAS", "^FTSE", "^FTMC"]
# S&P 500, VIX, Brent, gold and sterling. Treated as known one trading day later.
US_TICKERS = ["^GSPC", "^VIX", "BZ=F", "GC=F", "GBPUSD=X"]


def stock_days(frame: pd.DataFrame) -> pd.DataFrame:
    """One stock's silver prices with price and total returns, and a rebuilt adjusted close.

    Yahoo's adjusted close applies only about 1% of most London dividends (prices are in pence and
    its adjustment treats them as pounds), so it is replaced. Closes are already adjusted for
    splits. The new `adj_close` reinvests dividends and equals the close on the latest day.
    """
    out = frame.sort_values("date").reset_index(drop=True).copy()
    previous = out["close"].shift()
    dividends = out["dividends"].fillna(0.0) if "dividends" in out else 0.0
    out["price_return_1d"] = out["close"] / previous - 1
    out["return_1d"] = (out["close"] + dividends) / previous - 1
    if len(out):
        growth = (1 + out["return_1d"].fillna(0.0)).cumprod()
        out["adj_close"] = out["close"].iloc[-1] * growth / growth.iloc[-1]
    return out


def market_days(frame: pd.DataFrame, lagged: bool) -> pd.DataFrame:
    """One index or market ticker. US markets close after London, so they are public a day later.

    These are price levels (the FTSE indices exclude dividends).
    """
    out = frame.sort_values("date").reset_index(drop=True).copy()
    out["return_1d"] = out["close"] / out["close"].shift() - 1
    dates = pd.to_datetime(out["date"])
    out["published_date"] = (dates + pd.offsets.BDay(1) if lagged else dates).dt.date
    return out
