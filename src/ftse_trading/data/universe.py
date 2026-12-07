"""Today's FTSE 350 without investment funds, with a cleaned sector (gate 1)."""

import datetime as dt
import io

import pandas as pd
import yfinance as yf

from ftse_trading.data.cleaning import find_unit_jumps
from ftse_trading.data.common import USER_AGENT, fetch, retry
from ftse_trading.data.prices import download_prices

PAGES = {"FTSE_100_Index": ("FTSE 100", 100), "FTSE_250_Index": ("FTSE 250", 250)}

FUND_LABELS = {
    "closed end investments",
    "collective investments",
    "equity investments",
    "hedge funds",
    "investment trusts",
}
# Listed funds that Wikipedia files under an operating-company label.
FUND_TICKERS = {
    "3IN.L",
    "GCP.L",
    "INPP.L",
    "PPET.L",
    "SEIT.L",
    "SEQI.L",
    "SOI.L",
    "SYNC.L",
    "UKW.L",
    "VEIL.L",
    "VOF.L",
}
# Operating companies that Wikipedia files under a fund label, with their correct sector.
NOT_FUNDS = {"EMG.L": "Financial Services"}

# Wikipedia mixes old and new ICB names. They are mapped to ICB supersectors.
SECTORS = {
    "Automobiles and Parts": [],
    "Banks": ["banks", "banking"],
    "Basic Resources": [
        "basic resources",
        "industrial metals and mining",
        "precious metals and mining",
    ],
    "Chemicals": ["chemicals"],
    "Construction and Materials": [
        "construction",
        "construction and materials",
        "engineering and construction",
    ],
    "Consumer Products and Services": [
        "consumer services",
        "home construction",
        "household goods and home construction",
        "leisure goods",
        "personal goods",
        "personal products",
    ],
    "Energy": [
        "alternative energy",
        "energy",
        "non-renewable energy",
        "oil and gas producers",
        "oil, gas and coal",
    ],
    "Financial Services": [
        "finance and credit services",
        "financial services",
        "general financial",
        "investment banking and brokerage services",
    ],
    "Food, Beverage and Tobacco": [
        "beverages",
        "food and drink",
        "food producers",
        "food, beverage and tobacco",
        "tobacco",
    ],
    "Health Care": [
        "health care",
        "medical equipment and services",
        "pharmaceuticals and biotechnology",
        "pharmaceuticals, biotechnology and marijuana producers",
    ],
    "Industrial Goods and Services": [
        "aerospace and defence",
        "aerospace and defense",
        "containers and packaging",
        "electronic and electrical equipment",
        "general industrials",
        "industrial engineering",
        "industrial goods and services",
        "industrial support services",
        "industrial transportation",
        "industrials",
        "support services",
    ],
    "Insurance": ["life insurance", "non-life insurance", "nonlife insurance"],
    "Media": ["media"],
    "Personal Care, Drug and Grocery Stores": [
        "consumer staples",
        "food and drug retailers",
        "personal care, drug and grocery stores",
    ],
    "Real Estate": [
        "real estate",
        "real estate investment and services",
        "real estate investment trusts",
    ],
    "Retail": ["retail", "retailers"],
    "Technology": ["consumer digital services", "software and computer services", "technology"],
    "Telecommunications": [
        "telecomms",
        "telecommunications",
        "telecommunications service providers",
    ],
    "Travel and Leisure": ["travel and leisure"],
    "Utilities": ["electricity", "gas, water and multi-utilities", "gas, water and multiutilities"],
}
_LABEL_TO_SECTOR = {label: sector for sector, labels in SECTORS.items() for label in labels}


def normalise_label(label: str) -> str:
    return " ".join(str(label).lower().replace("&", " and ").split())


def to_yahoo(epic: str) -> str:
    """London ticker to the Yahoo form, for example 'BT.A' to 'BT-A.L' and 'BP.' to 'BP.L'."""
    return str(epic).split("[")[0].strip().rstrip(".").replace(".", "-") + ".L"


def parse_constituents(html: str, index_name: str, size: int) -> pd.DataFrame:
    """The constituent table of one Wikipedia page, as company, ticker, index and sector label."""
    for table in pd.read_html(io.StringIO(html), flavor="lxml"):
        columns = {str(c): c for c in table.columns}
        ticker = next((c for n, c in columns.items() if n.startswith("Ticker")), None)
        sector = next((c for n, c in columns.items() if "sector" in n.lower()), None)
        if ticker is not None and sector is not None and abs(len(table) - size) <= 5:
            return pd.DataFrame(
                {
                    "company": table[columns["Company"]].astype(str),
                    "ticker": table[ticker].map(to_yahoo),
                    "index_name": index_name,
                    "source_label": table[sector].astype(str),
                }
            )
    raise ValueError(f"{index_name}: constituent table not found")


def build_universe(constituents: pd.DataFrame, as_of: dt.date) -> pd.DataFrame:
    """Remove investment funds and add the supersector. An unknown label is an error."""
    labels = constituents["source_label"].map(normalise_label)
    fund = (labels.isin(FUND_LABELS) | constituents["ticker"].isin(FUND_TICKERS)) & ~constituents[
        "ticker"
    ].isin(NOT_FUNDS)
    out = constituents[~fund].copy()
    override = out["ticker"].map(NOT_FUNDS)
    out["sector"] = override.fillna(out["source_label"].map(normalise_label).map(_LABEL_TO_SECTOR))
    unknown = sorted(out.loc[out["sector"].isna(), "source_label"].unique())
    if unknown:
        raise ValueError(f"Unmapped sector labels: {unknown}")
    out["downloaded_on"] = as_of
    return out.sort_values("ticker").reset_index(drop=True)


SUPPORTED_CURRENCIES = {"GBp", "GBP", "USD", "EUR"}


def quote_currency(ticker: str) -> tuple[str, bool]:
    """(quote currency, whether the history has a break that a currency change would cause)."""

    def once() -> tuple[str, bool]:
        source = yf.Ticker(ticker)
        history = source.history(period="max", auto_adjust=False)
        currency = source.get_history_metadata()["currency"]
        foreign = currency not in ("GBp", "GBP")
        return currency, foreign and not find_unit_jumps(history["Close"]).empty

    return retry(once)


def add_currency(members: pd.DataFrame, lookup=quote_currency) -> pd.DataFrame:
    """Add the quote currency. Stocks that cannot be converted safely are dropped and listed."""
    found = {ticker: lookup(ticker) for ticker in members["ticker"]}
    bad = {t: c for t, (c, changed) in found.items() if changed or c not in SUPPORTED_CURRENCIES}
    if bad:
        print(f"Dropped for an unsupported or changing quote currency: {bad}")
    out = members[~members["ticker"].isin(bad)].copy()
    out["currency"] = out["ticker"].map(lambda t: found[t][0])
    return out.reset_index(drop=True)


def current_currency(ticker: str) -> str:
    return download_prices(ticker, period="5d")[1]


def changed_currencies(members: pd.DataFrame, lookup=current_currency) -> dict[str, str]:
    """Stocks whose quote currency is no longer the one saved with the universe."""
    changed = {}
    for ticker, saved in zip(members["ticker"], members["currency"], strict=True):
        try:
            now = lookup(ticker)
        except Exception as error:  # one failed lookup must not stop the daily run
            print(f"WARNING: currency not checked for {ticker}: {error}")
            continue
        if now and now != saved:
            changed[ticker] = now
    return changed


def download_universe(as_of: dt.date) -> pd.DataFrame:
    frames = []
    for page, (index_name, size) in PAGES.items():
        url = f"https://en.wikipedia.org/wiki/{page}"
        html = fetch(url, headers={"User-Agent": USER_AGENT}).text
        frames.append(parse_constituents(html, index_name, size))
    return add_currency(build_universe(pd.concat(frames, ignore_index=True), as_of))
