"""FRED series from the keyless CSV endpoint."""

import io

import pandas as pd

from ftse_trading.data.common import fetch

URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"


def parse_fred_csv(text: str) -> pd.DataFrame:
    """Parse FRED CSV into date and value. Missing values are dropped."""
    frame = pd.read_csv(io.StringIO(text), na_values=["."])
    frame.columns = ["date", "value"]
    frame["date"] = pd.to_datetime(frame["date"]).dt.date
    return frame.dropna().reset_index(drop=True)


def download_fred(series: str = "DGS10") -> pd.DataFrame:
    # No custom headers: FRED closes the connection when the User-Agent is not a known client.
    return parse_fred_csv(fetch(URL.format(series=series)).text)
