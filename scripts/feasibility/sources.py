"""Test which sources, and which later services, are reachable from serverless compute."""

import argparse
import io
import json
import sys
import time
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--src", required=True)
parser.add_argument("--out-dir", type=Path, required=True)
args = parser.parse_args()
sys.path.insert(0, args.src)

from ftse_trading.data import boe, sample  # noqa: E402
from ftse_trading.data.common import fetch  # noqa: E402

results = sample.run(args.out_dir)

# The full yield-curve archive, and the services used for snapshots (M2) and the daily message (M7).
OTHER = {
    "boe_curve_history": boe.CURVE_URL.format(name=boe.CURVE_HISTORY),
    "github": "https://api.github.com",
    "huggingface": "https://huggingface.co/api/datasets?limit=1",
    "telegram": "https://api.telegram.org",
}
for name, url in OTHER.items():
    try:
        response = requests.get(url, headers=boe.HEADERS, timeout=60)
        results[name] = {
            "ok": response.ok,
            "detail": f"HTTP {response.status_code}, {len(response.content)} bytes",
        }
    except requests.RequestException as error:
        results[name] = {"ok": False, "detail": f"{type(error).__name__}: {error}"[:300]}


def bulk_prices() -> str:
    """Full history for today's constituents, to see whether Yahoo throttles serverless."""
    tickers = []
    for page in sample.CONSTITUENT_PAGES:
        html = fetch(f"https://en.wikipedia.org/wiki/{page}", headers=boe.HEADERS).text
        for table in pd.read_html(io.StringIO(html), flavor="lxml"):
            column = [c for c in table.columns if str(c).startswith("Ticker")]
            if column and len(table) >= 100:
                tickers += [
                    str(t).split("[")[0].strip().rstrip(".").replace(".", "-") + ".L"
                    for t in table[column[0]].dropna()
                ]
    started = time.monotonic()
    data = yf.download(
        tickers, start="2005-01-01", auto_adjust=False, group_by="ticker", progress=False
    )
    counts = [
        int(data[t]["Close"].count()) for t in tickers if t in data.columns.get_level_values(0)
    ]
    return (
        f"{sum(c > 0 for c in counts)} of {len(tickers)} tickers, {sum(counts)} rows, "
        f"{time.monotonic() - started:.0f} seconds"
    )


try:
    results["yfinance_bulk"] = {"ok": True, "detail": bulk_prices()}
except Exception as error:
    results["yfinance_bulk"] = {"ok": False, "detail": f"{type(error).__name__}: {error}"[:300]}

for name, result in results.items():
    print("RESULT", name, json.dumps(result))
