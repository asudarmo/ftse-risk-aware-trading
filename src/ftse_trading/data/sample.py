"""Download a small sample from every source. Used to check feasibility, locally and on Databricks.

Run with `uv run python -m ftse_trading.data.sample`. One source failing does not stop the others.
"""

import argparse
from collections.abc import Callable
from pathlib import Path

from ftse_trading.data import boe, fred, ons, prices
from ftse_trading.data.common import USER_AGENT, fetch, save_raw

CONSTITUENT_PAGES = ["FTSE_100_Index", "FTSE_250_Index"]


def sample_yfinance(out_dir: Path) -> str:
    notes = []
    for ticker in prices.SAMPLE_TICKERS:
        frame, currency = prices.download_prices(ticker)
        name = f"yfinance_{ticker.strip('^').replace('.', '_')}"
        save_raw(frame, name, out_dir)
        jumps = len(prices.find_unit_jumps(frame.set_index("date")["close"]))
        notes.append(
            f"{ticker} {currency} {frame['date'].min()} to {frame['date'].max()}, {jumps} jumps"
        )
    return " | ".join(notes)


def sample_fred(out_dir: Path) -> str:
    frame = fred.download_fred("DGS10")
    save_raw(frame, "fred_DGS10", out_dir)
    return f"DGS10 {frame['date'].min()} to {frame['date'].max()}"


def sample_boe(out_dir: Path) -> str:
    notes = []
    for code, name in boe.SERIES.items():
        frame = boe.download_series(code)
        save_raw(frame, f"boe_{name}", out_dir)
        notes.append(f"{name} {frame['date'].min()} to {frame['date'].max()}")
    curve = boe.download_gilt_curve()
    save_raw(curve, "boe_gilt_curve", out_dir)
    notes.append(f"gilt 2y and 10y {curve['date'].min()} to {curve['date'].max()}")
    return " | ".join(notes)


def sample_ons(out_dir: Path) -> str:
    months, versions = ons.download_series()
    save_raw(months, "ons_cpih_annual", out_dir)
    save_raw(versions, "ons_cpih_releases", out_dir)
    return f"CPIH {months['month'].min()} to {months['month'].max()}, {len(versions)} releases"


def sample_constituents(out_dir: Path) -> str:
    """Reachability only. The constituent source is chosen at gate 1."""
    sizes = []
    for page in CONSTITUENT_PAGES:
        url = f"https://en.wikipedia.org/wiki/{page}"
        sizes.append(f"{page} {len(fetch(url, headers={'User-Agent': USER_AGENT}).content)} bytes")
    return " | ".join(sizes)


SOURCES: dict[str, Callable[[Path], str]] = {
    "yfinance": sample_yfinance,
    "fred": sample_fred,
    "boe": sample_boe,
    "ons": sample_ons,
    "wikipedia": sample_constituents,
}


def run(out_dir: Path, sources: dict[str, Callable[[Path], str]] = SOURCES) -> dict[str, dict]:
    results = {}
    for name, func in sources.items():
        try:
            results[name] = {"ok": True, "detail": func(out_dir)}
        except Exception as error:
            results[name] = {"ok": False, "detail": f"{type(error).__name__}: {error}"[:300]}
        print(f"{name}: {'OK' if results[name]['ok'] else 'FAILED'} - {results[name]['detail']}")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=Path("data/raw"))
    results = run(parser.parse_args().out_dir)
    if not all(r["ok"] for r in results.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
