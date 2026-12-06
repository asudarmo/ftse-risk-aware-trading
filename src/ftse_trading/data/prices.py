"""Daily prices from yfinance."""

import datetime as dt
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

from ftse_trading.data.cleaning import find_unit_jumps
from ftse_trading.data.common import retry
from ftse_trading.data.gold import INDEX_TICKERS, US_TICKERS

__all__ = [
    "INDEX_TICKERS",
    "SAMPLE_TICKERS",
    "US_TICKERS",
    "corporate_action_tickers",
    "download_many",
    "download_prices",
    "drop_incomplete",
    "find_unit_jumps",
    "last_trading_days",
]

SAMPLE_TICKERS = ["LLOY.L", "AV.L", "^FTAS", "^FTSE", "^FTMC"]

COLUMNS = [
    "ticker",
    "date",
    "open",
    "high",
    "low",
    "close",
    "adj_close",
    "volume",
    "dividends",
    "stock_splits",
]


def _tidy(history: pd.DataFrame, ticker: str) -> pd.DataFrame:
    """One ticker's yfinance table as lower-case columns, without empty calendar rows."""
    frame = history.reset_index()
    frame.columns = [str(c).lower().replace(" ", "_") for c in frame.columns]
    frame["date"] = pd.to_datetime(frame["date"]).dt.date
    frame.insert(0, "ticker", ticker)
    frame = frame.reindex(columns=COLUMNS)
    frame[["dividends", "stock_splits"]] = frame[["dividends", "stock_splits"]].fillna(0.0)
    return frame.dropna(subset=["close"]).reset_index(drop=True)


def download_prices(ticker: str, period: str = "max") -> tuple[pd.DataFrame, str]:
    """Return unadjusted daily prices (with adj_close) and the quote currency (GBp is pence)."""

    def once() -> tuple[pd.DataFrame, str]:
        source = yf.Ticker(ticker)
        history = source.history(period=period, auto_adjust=False)
        if history.empty:
            raise ValueError(f"{ticker}: empty response")
        return history, source.get_history_metadata().get("currency", "")

    history, currency = retry(once)
    return _tidy(history, ticker), currency


def download_many(tickers: list[str], start: dt.date, rounds: int = 3) -> pd.DataFrame:
    """Download many tickers from `start`, asking again for any that came back empty."""
    frames: list[pd.DataFrame] = []
    missing = list(tickers)
    for _ in range(rounds):
        if not missing:
            break
        data = retry(
            lambda: yf.download(
                missing,
                start=start.isoformat(),
                auto_adjust=False,
                actions=True,
                group_by="ticker",
                progress=False,
                multi_level_index=True,
            )
        )
        got = []
        for ticker in missing:
            if ticker not in data.columns.get_level_values(0):
                continue
            frame = _tidy(data[ticker], ticker)
            if not frame.empty:
                frames.append(frame)
                got.append(ticker)
        missing = [t for t in missing if t not in got]
    if not frames:
        return pd.DataFrame(columns=COLUMNS)
    return pd.concat(frames, ignore_index=True)


def drop_incomplete(frame: pd.DataFrame, now: dt.datetime) -> pd.DataFrame:
    """Remove unfinished and weekend rows.

    London rows for today are kept from 17:00. US and global markets are still trading then, so
    their rows for today are never kept.
    """
    london = now.astimezone(ZoneInfo("Europe/London"))
    yesterday = london.date() - dt.timedelta(days=1)
    last_london = london.date() if london.hour >= 17 else yesterday
    is_us = frame["ticker"].isin(US_TICKERS)
    complete = (is_us & (frame["date"] <= yesterday)) | (~is_us & (frame["date"] <= last_london))
    weekday = pd.to_datetime(frame["date"]).dt.day_of_week < 5
    return frame[complete & weekday].reset_index(drop=True)


def last_trading_days(frame: pd.DataFrame, days: int = 10) -> pd.DataFrame:
    """The latest `days` rows of each ticker."""
    return frame.sort_values(["ticker", "date"]).groupby("ticker").tail(days).reset_index(drop=True)


def corporate_action_tickers(window: pd.DataFrame) -> list[str]:
    """Tickers with a dividend or split in the window. Their past prices have been restated."""
    action = (window["dividends"] != 0) | (window["stock_splits"] != 0)
    return sorted(window.loc[action, "ticker"].unique())
