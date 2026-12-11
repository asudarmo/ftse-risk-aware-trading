"""Local download mode: build silver and gold parquet from the landing CSV files.

It follows the same steps as the Databricks pipeline and uses the same cleaning and gold functions.
Run with `uv run python -m ftse_trading.data.local --download`.
"""

import argparse
import datetime as dt
from pathlib import Path

import pandas as pd

from ftse_trading.data import cleaning, gold, ingest
from ftse_trading.data.gold import FX_TICKERS
from ftse_trading.data.prices import INDEX_TICKERS, US_TICKERS

INTERNAL = ["downloaded_at", "raw_close", "raw_dividends", "status", "reason"]


def merge_landing(folder: Path, keys: list[str]) -> pd.DataFrame:
    """All files of one dataset, keeping the most recently downloaded row for each key."""
    frame = pd.concat([pd.read_csv(f) for f in sorted(folder.glob("*.csv"))], ignore_index=True)
    for column in ["date", "published_date"]:
        if column in frame:
            frame[column] = pd.to_datetime(frame[column]).dt.date
    frame = frame.sort_values("downloaded_at", kind="stable").drop_duplicates(keys, keep="last")
    return frame.sort_values(keys).reset_index(drop=True)


def build(landing: Path) -> dict[str, pd.DataFrame]:
    members = ingest.latest_universe(landing)
    stocks = set(members["ticker"])
    merged = merge_landing(landing / "prices", ["ticker", "date"])
    checked = pd.concat(
        [
            cleaning.check_prices(group, is_stock=ticker in stocks)
            for ticker, group in merged.groupby("ticker")
        ],
        ignore_index=True,
    )
    silver = checked[checked["status"] != "dropped"]
    quarantine = checked[checked["status"] != "ok"]
    currency = members.set_index("ticker")["currency"]
    fx = {code: silver[silver["ticker"] == pair] for code, pair in FX_TICKERS.items()}
    gold_prices = pd.concat(
        [
            gold.stock_days(gold.to_sterling(g, fx.get(currency[t]), currency[t]))
            for t, g in silver.groupby("ticker")
            if t in stocks
        ],
        ignore_index=True,
    ).merge(
        members[["ticker", "company", "index_name", "sector", "currency"]], on="ticker", how="left"
    )
    gold_market = pd.concat(
        [
            gold.market_days(g, lagged=t in US_TICKERS)
            for t, g in silver.groupby("ticker")
            if t in INDEX_TICKERS + US_TICKERS
        ],
        ignore_index=True,
    )
    return {
        "silver_prices": silver,
        "quarantine_prices": quarantine,
        "gold_prices_daily": gold_prices.drop(columns=INTERNAL, errors="ignore"),
        "gold_market_daily": gold_market.drop(columns=INTERNAL, errors="ignore"),
        "gold_macro": merge_landing(landing / "macro", ["series", "date"]),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--landing", type=Path, default=Path("data/raw/landing"))
    parser.add_argument("--out-dir", type=Path, default=Path("data/interim"))
    parser.add_argument("--download", action="store_true", help="Download before building")
    parser.add_argument(
        "--end-date",
        type=dt.date.fromisoformat,
        help="Reproduction: cut the download at this day (the published results use 2026-12-04)",
    )
    parser.add_argument(
        "--refresh-universe",
        action="store_true",
        help="Download today's constituents instead of the committed list",
    )
    parser.add_argument("--mode", choices=["auto", "backfill", "daily"], default="auto")
    args = parser.parse_args()
    if args.download:
        ingest.run(
            args.landing,
            args.mode,
            dt.datetime.now(dt.UTC),
            end_date=args.end_date,
            refresh_universe=args.refresh_universe,
        )
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for name, frame in build(args.landing).items():
        frame.to_parquet(args.out_dir / f"{name}.parquet", index=False)
        print(f"{name}: {len(frame)} rows")


if __name__ == "__main__":
    main()
