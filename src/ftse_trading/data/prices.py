"""Daily prices from yfinance, and the check for 100x unit jumps."""

import pandas as pd
import yfinance as yf

from ftse_trading.data.common import retry

SAMPLE_TICKERS = ["LLOY.L", "AV.L", "^FTAS", "^FTSE", "^FTMC"]


def download_prices(ticker: str, period: str = "max") -> tuple[pd.DataFrame, str]:
    """Return unadjusted daily prices (with adj_close) and the quote currency (GBp is pence)."""

    def once() -> tuple[pd.DataFrame, str]:
        source = yf.Ticker(ticker)
        history = source.history(period=period, auto_adjust=False)
        if history.empty:
            raise ValueError(f"{ticker}: empty response")
        return history, source.get_history_metadata().get("currency", "")

    history, currency = retry(once)
    frame = history.reset_index()
    frame.columns = [c.lower().replace(" ", "_") for c in frame.columns]
    frame["date"] = frame["date"].dt.date
    frame.insert(0, "ticker", ticker)
    return frame, currency


def find_unit_jumps(close: pd.Series, factor: float = 100.0, tolerance: float = 0.5) -> pd.Series:
    """Return day-on-day price ratios that look like a pence and pounds mix-up.

    A ratio counts if it is within `tolerance` (as a share) of `factor` or of 1 / `factor`,
    so ordinary large moves are ignored.
    """
    ratio = close.dropna() / close.dropna().shift()
    up = (ratio / factor - 1).abs() <= tolerance
    down = (ratio * factor - 1).abs() <= tolerance
    return ratio[up | down]
