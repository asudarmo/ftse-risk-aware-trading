"""FTSE 100 and FTSE 250 members on an earlier date, from Wikipedia page revisions.

Used for the survivorship check in M6 (gate 1): the test period is run again with only the companies
that were members in January 2022. Old pages list tickers but not always sectors, so the sector
comes from the current universe.
"""

import datetime as dt
import io
from pathlib import Path

import pandas as pd
import requests

from ftse_trading.data.universe import to_yahoo

API = "https://en.wikipedia.org/w/api.php"
PAGE = "https://en.wikipedia.org/w/index.php"
HEADERS = {"User-Agent": "ftse-capstone-research/0.1 (non-commercial course project)"}
PAGES = {"FTSE 100": ("FTSE 100 Index", 100), "FTSE 250": ("FTSE 250 Index", 250)}
TICKER_COLUMNS = ("Ticker", "EPIC")


def revision_on(title: str, day: dt.date) -> int:
    """The id of the last revision of a page made on or before the end of `day`."""
    params = {
        "action": "query",
        "prop": "revisions",
        "titles": title,
        "rvlimit": 1,
        "rvstart": f"{day.isoformat()}T23:59:59Z",
        "rvdir": "older",
        "rvprop": "ids",
        "format": "json",
    }
    reply = requests.get(API, params=params, headers=HEADERS, timeout=60)
    reply.raise_for_status()
    page = next(iter(reply.json()["query"]["pages"].values()))
    return int(page["revisions"][0]["revid"])


def parse_members(html: str, index_name: str, size: int) -> pd.DataFrame:
    """The table of about `size` companies with a ticker column, as company, ticker and index."""
    for table in pd.read_html(io.StringIO(html), flavor="lxml"):
        names = {str(c): c for c in table.columns}
        ticker = next((c for n, c in names.items() if n.startswith(TICKER_COLUMNS)), None)
        company = next((c for n, c in names.items() if n.startswith("Company")), None)
        if ticker is not None and company is not None and abs(len(table) - size) <= 5:
            return pd.DataFrame(
                {
                    "company": table[company].astype(str),
                    "ticker": table[ticker].map(to_yahoo),
                    "index_name": index_name,
                }
            )
    raise ValueError(f"{index_name}: member table not found")


def members_on(day: dt.date) -> pd.DataFrame:
    parts = []
    for index_name, (title, size) in PAGES.items():
        revision = revision_on(title, day)
        reply = requests.get(PAGE, params={"oldid": revision}, headers=HEADERS, timeout=60)
        reply.raise_for_status()
        part = parse_members(reply.text, index_name, size)
        part["revision"] = revision
        parts.append(part)
    return pd.concat(parts, ignore_index=True)


def main() -> None:
    day = dt.date(2022, 1, 31)
    out = members_on(day)
    path = Path("data/raw") / f"members_{day.isoformat()}.csv"
    out.to_csv(path, index=False)
    print(f"{len(out)} members on {day} written to {path}")


if __name__ == "__main__":
    main()
