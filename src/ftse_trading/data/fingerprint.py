"""Row counts and checksums of a download, so a reviewer can compare theirs with the published one.

The checksums hold no values. They cover the raw prices, volumes, dividends and splits of each
ticker up to the end date, and each macro series. Adjusted closes are left out because Yahoo
restates them whenever a later dividend arrives. A checksum changes if one value differs, so the
comparison reports which tickers and which kind of field differ.
"""

import argparse
import datetime as dt
import hashlib
from pathlib import Path

import pandas as pd

PRICE_FIELDS = ["open", "high", "low", "close", "volume", "stock_splits"]
FILE = Path(__file__).resolve().parents[3] / "reference" / "download_fingerprint.csv"
PUBLISHED_END = dt.date(2026, 12, 7)
# Yahoo restates these two futures series after the fact, so a checksum difference is expected.
REVISED_FUTURES = {"BZ=F", "GC=F"}
RECENT_DAYS = 3  # Yahoo revises the volume and sometimes the price of the latest days
COLUMNS = [
    "kind",
    "name",
    "rows",
    "first_date",
    "last_date",
    "checksum_main",
    "checksum_recent",
    "checksum_dividends",
]


def _digest(frame: pd.DataFrame, decimals: int) -> str:
    text = frame.round(decimals).to_csv(index=False, float_format="%.6f")
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _read(folder: Path) -> pd.DataFrame:
    files = sorted(folder.glob("*.csv"))
    frame = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    return frame.sort_values("downloaded_at", kind="stable")


def fingerprint(landing: Path, end: dt.date, recent: int = RECENT_DAYS) -> pd.DataFrame:
    """One row per ticker and per macro series, using rows dated on or before `end`.
    The last `recent` days of a ticker have their own checksum, because they are revised."""
    prices = _read(landing / "prices").drop_duplicates(["ticker", "date"], keep="last")
    prices = prices[pd.to_datetime(prices["date"]).dt.date <= end].sort_values(["ticker", "date"])
    rows = []
    for ticker, g in prices.groupby("ticker"):
        rows.append(
            {
                "kind": "price",
                "name": ticker,
                "rows": len(g),
                "first_date": g["date"].min(),
                "last_date": g["date"].max(),
                "checksum_main": _digest(g[["date", *PRICE_FIELDS]].iloc[:-recent], 4),
                "checksum_recent": _digest(g[["date", *PRICE_FIELDS]].iloc[-recent:], 4),
                "checksum_dividends": _digest(g[["date", "dividends"]], 4),
            }
        )
    series = _read(landing / "macro").drop_duplicates(["series", "date"], keep="last")
    series = series[pd.to_datetime(series["published_date"]).dt.date <= end]
    for name, g in series.sort_values(["series", "date"]).groupby("series"):
        rows.append(
            {
                "kind": "macro",
                "name": name,
                "rows": len(g),
                "first_date": g["date"].min(),
                "last_date": g["date"].max(),
                "checksum_main": _digest(g[["date", "value", "published_date"]], 6),
                "checksum_recent": "",
                "checksum_dividends": "",
            }
        )
    return pd.DataFrame(rows, columns=COLUMNS)


def compare(mine: pd.DataFrame, published: pd.DataFrame) -> pd.DataFrame:
    """One row per ticker or series that differs, with what differs and whether it is expected.

    Expected: revised dividends on a stock, revised volume or prices on the latest days, the two
    futures series that Yahoo restates, and extra latest days on a market that closes after London
    (the published download was taken before those closes). Anything else needs a look: missing
    tickers, row gaps and changed history."""
    joined = published.merge(mine, on=["kind", "name"], how="outer", suffixes=("_pub", "_mine"))
    out = []
    for r in joined.itertuples():
        if pd.isna(r.rows_mine):
            out.append((r.kind, r.name, "missing in your download", "check"))
        elif pd.isna(r.rows_pub):
            out.append((r.kind, r.name, "not in the published list", "check"))
        else:
            gaps, values = [], []
            extra = (
                r.kind == "price"
                and not r.name.endswith(".L")
                and 0 < r.rows_mine - r.rows_pub <= RECENT_DAYS
                and r.last_date_mine > r.last_date_pub
            )
            if r.rows_mine != r.rows_pub:
                gaps.append(f"rows {int(r.rows_mine)} against {int(r.rows_pub)}")
            if r.last_date_mine != r.last_date_pub:
                gaps.append(f"last date {r.last_date_mine} against {r.last_date_pub}")
            if extra:
                gaps = []
                values.append("extra latest days")
            if not extra:
                if r.checksum_main_mine != r.checksum_main_pub:
                    values.append("prices or values differ")
                recent = (r.checksum_recent_mine or "") != (r.checksum_recent_pub or "")
                if recent:
                    values.append("latest days differ")
                if (r.checksum_dividends_mine or "") != (r.checksum_dividends_pub or ""):
                    values.append("dividends differ")
            if not gaps and not values:
                continue
            allowed = {"latest days differ", "extra latest days"}
            if r.name in REVISED_FUTURES:
                allowed |= {"prices or values differ", "dividends differ"}
            elif r.kind == "price":
                allowed |= {"dividends differ"}
            revised = set(values) <= allowed
            status = "expected" if revised and not gaps else "check"
            out.append((r.kind, r.name, "; ".join(gaps + values), status))
    frame = pd.DataFrame(out, columns=["kind", "name", "difference", "status"])
    return frame.sort_values(["status", "kind", "name"]).reset_index(drop=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--landing", type=Path, default=Path("data/raw/landing"))
    parser.add_argument("--end-date", type=dt.date.fromisoformat, default=PUBLISHED_END)
    parser.add_argument("--file", type=Path, default=FILE)
    parser.add_argument(
        "--write", action="store_true", help="Write the published file (maintainer)"
    )
    args = parser.parse_args()
    mine = fingerprint(args.landing, args.end_date)
    if args.write:
        mine.to_csv(args.file, index=False, lineterminator="\n")
        print(f"Wrote {len(mine)} rows to {args.file}")
        return
    differences = compare(mine, pd.read_csv(args.file, keep_default_na=False))
    print(f"{len(mine)} tickers and series checked against {args.file.name}")
    if differences.empty:
        print("Everything matches.")
        return
    needs_check = differences[differences["status"] == "check"]
    expected = differences[differences["status"] == "expected"]
    print(f"{len(needs_check)} need a look (missing tickers, row gaps or unexplained differences).")
    if len(needs_check):
        print(needs_check.drop(columns="status").to_string(index=False))
    print(f"{len(expected)} are expected revisions (dividends, latest days, two futures series).")
    if len(expected):
        print(expected.drop(columns="status").to_string(index=False))


if __name__ == "__main__":
    main()
