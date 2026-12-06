"""ONS time series and their past snapshots."""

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
    """One row per past snapshot of the series. `replaced_at` is when a newer one replaced it."""
    rows = payload.get("versions", [])
    return pd.DataFrame(
        {
            "version": [r["label"] for r in rows],
            "replaced_at": pd.to_datetime([r["updateDate"] for r in rows], utc=True),
            "uri": [r["uri"] for r in rows],
        }
    )


def download_series(uri: str = CPIH_ANNUAL) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (monthly values, past snapshots). A snapshot is at BASE + uri + '/data'."""
    payload = fetch(f"{BASE}{uri}/data", headers=HEADERS).json()
    return parse_months(payload), parse_versions(payload)
