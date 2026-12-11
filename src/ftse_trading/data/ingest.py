"""Write one dated CSV per dataset into the landing folder (a local folder or a Databricks Volume).

Layout: <landing>/universe, <landing>/prices and <landing>/macro. Every row carries `downloaded_at`,
so the silver layer can keep the newest copy of a (ticker, date) or (series, date).
"""

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd

from ftse_trading.data import macro, prices, universe

HISTORY_START = dt.date(2004, 1, 1)
PINNED_UNIVERSE = Path(__file__).resolve().parents[3] / "reference" / "ftse350_universe.csv"
DAILY_DAYS = 10
MAX_MISSING_SHARE = 0.02
CURRENCY_CHECK_DAY = 0  # Monday


def choose_mode(landing: Path) -> str:
    """Backfill until one has finished, then daily. Macro is written last, so it marks the end."""
    return "daily" if list((landing / "macro").glob("macro_backfill_*.csv")) else "backfill"


def days_to_fetch(landing: Path, now: dt.datetime) -> int:
    """10 trading days, or more if the last complete download is older than that."""
    stamps = [f.stem.rsplit("_", 1)[-1] for f in (landing / "macro").glob("macro_*.csv")]
    if not stamps:
        return DAILY_DAYS
    last = dt.datetime.strptime(max(stamps), "%Y%m%dT%H%M%SZ").date()
    return max(DAILY_DAYS, int(np.busday_count(last, now.date())) + 2)


def latest_universe(landing: Path) -> pd.DataFrame | None:
    files = sorted((landing / "universe").glob("universe_*.csv"))
    return pd.read_csv(files[-1]) if files else None


def pinned_universe() -> pd.DataFrame:
    """The committed constituent list (Wikipedia, CC BY-SA 4.0), see reference/README.md."""
    return pd.read_csv(PINNED_UNIVERSE)


def cut_at(prices_frame: pd.DataFrame, macro_frame: pd.DataFrame, end: dt.date):
    """Keep what was known on `end`: prices up to that day and macro values published by then."""
    prices_frame = prices_frame[pd.to_datetime(prices_frame["date"]).dt.date <= end]
    macro_frame = macro_frame[pd.to_datetime(macro_frame["published_date"]).dt.date <= end]
    return prices_frame.reset_index(drop=True), macro_frame.reset_index(drop=True)


def write(frame: pd.DataFrame, folder: Path, name: str, now: dt.datetime) -> int:
    if frame.empty:
        raise ValueError(f"{name}: no rows downloaded")
    folder.mkdir(parents=True, exist_ok=True)
    stamped = frame.assign(downloaded_at=now.strftime("%Y-%m-%dT%H:%M:%SZ"))
    stamped.to_csv(folder / f"{name}_{now:%Y%m%dT%H%M%SZ}.csv", index=False)
    print(f"{name}: {len(frame)} rows")
    return len(frame)


def fetch_prices(
    tickers: list[str],
    daily: bool,
    now: dt.datetime,
    download=prices.download_many,
    days: int = DAILY_DAYS,
) -> pd.DataFrame:
    """Backfill: full history. Daily: the last `days` trading days, plus the full history of any
    ticker with a dividend or split in that window, because Yahoo restates its past prices."""
    if not daily:
        return prices.drop_incomplete(download(tickers, HISTORY_START), now)
    recent = download(tickers, now.date() - dt.timedelta(days=2 * days + 10))
    window = prices.last_trading_days(prices.drop_incomplete(recent, now), days)
    restated = prices.corporate_action_tickers(window)
    if not restated:
        return window
    print(f"Full history again for {len(restated)} tickers with a dividend or split")
    full = prices.drop_incomplete(download(restated, HISTORY_START), now)
    # A ticker whose full download failed keeps its recent window.
    failed = sorted(set(restated) - set(full["ticker"]))
    if failed:
        print(f"WARNING: full history not refreshed, rerun while the dividend is recent: {failed}")
    kept = window[~window["ticker"].isin(full["ticker"].unique())]
    return pd.concat([kept, full], ignore_index=True)


def run(
    landing: Path,
    mode: str = "auto",
    now: dt.datetime | None = None,
    end_date: dt.date | None = None,
    refresh_universe: bool = False,
) -> dict[str, int]:
    """`end_date` pins a reproduction run: a full history cut at that day. By default the first run
    uses the committed constituent list, and `refresh_universe` downloads today's list instead."""
    now = now or dt.datetime.now(dt.UTC)
    mode = choose_mode(landing) if mode == "auto" else mode
    if end_date and mode != "backfill":
        raise ValueError("A fixed end date needs a full download (backfill) into an empty landing")
    daily = mode == "daily"
    days = days_to_fetch(landing, now)
    print(f"Mode: {mode}" + (f", last {days} trading days" if daily else ""))
    counts = {}

    members = latest_universe(landing)
    if members is None:
        members = universe.download_universe(now.date()) if refresh_universe else pinned_universe()
        counts["universe"] = write(members, landing / "universe", "universe", now)
    elif now.weekday() == CURRENCY_CHECK_DAY:
        changed = universe.changed_currencies(members)
        if changed:
            raise RuntimeError(f"Quote currency changed, review before downloading: {changed}")

    stocks = sorted(members["ticker"])
    tickers = stocks + prices.INDEX_TICKERS + prices.US_TICKERS
    frame = fetch_prices(tickers, daily, now, days=days)
    missing = sorted(set(tickers) - set(frame["ticker"]))
    print(f"Tickers with no data: {missing}")
    benchmarks_missing = set(missing) & set(prices.INDEX_TICKERS + prices.US_TICKERS)
    if benchmarks_missing or len(missing) > MAX_MISSING_SHARE * len(tickers):
        raise RuntimeError(f"Too much price data missing: {missing}")
    series = macro.download_macro(daily=daily, days=days)
    if end_date:
        frame, series = cut_at(frame, series, end_date)
        print(f"Cut at {end_date}: {len(frame)} price rows, {len(series)} macro rows")
    counts["prices"] = write(frame, landing / "prices", f"prices_{mode}", now)
    counts["macro"] = write(series, landing / "macro", f"macro_{mode}", now)
    return counts
