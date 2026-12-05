"""ONS time series (CPIH annual rate) and the dates each release was published."""

import pandas as pd

from ftse_trading.data.common import USER_AGENT, fetch

BASE = "https://www.ons.gov.uk"
CPIH_ANNUAL = "/economy/inflationandpriceindices/timeseries/l55o/mm23"
HEADERS = {"User-Agent": USER_AGENT}


def parse_months(payload: dict) -> pd.DataFrame:
    """Monthly values. `month` is the reference month, not the publication date."""
    rows = payload["months"]
    return pd.DataFrame(
        {
            "month": [pd.to_datetime(r["date"], format="%Y %b").date() for r in rows],
            "value": [float(r["value"]) for r in rows],
        }
    )


def parse_versions(payload: dict) -> pd.DataFrame:
    """One row per past release of the series, with the time it was published."""
    rows = payload.get("versions", [])
    return pd.DataFrame(
        {
            "version": [r["label"] for r in rows],
            "published_at": pd.to_datetime([r["updateDate"] for r in rows], utc=True),
            "uri": [r["uri"] for r in rows],
        }
    )


def download_series(uri: str = CPIH_ANNUAL) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (monthly values, release history). A past release is at BASE + uri + '/data'."""
    payload = fetch(f"{BASE}{uri}/data", headers=HEADERS).json()
    return parse_months(payload), parse_versions(payload)
