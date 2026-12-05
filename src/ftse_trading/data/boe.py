"""Bank of England: database series (Bank Rate, SONIA) and the nominal gilt yield curve."""

import datetime as dt
import io
import zipfile
from collections.abc import Iterable

import openpyxl
import pandas as pd

from ftse_trading.data.common import USER_AGENT, fetch

IADB_URL = (
    "https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp?csv.x=yes"
    "&Datefrom={start}&Dateto=now&SeriesCodes={code}&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N"
)
CURVE_URL = "https://www.bankofengland.co.uk/-/media/boe/files/statistics/yield-curves/{name}"
CURVE_LATEST = "latest-yield-curve-data.zip"  # current month
CURVE_HISTORY = "glcnominalddata.zip"  # 1979 to the end of last month, about 40 MB

SERIES = {"IUDBEDR": "bank_rate", "IUDSOIA": "sonia"}
HEADERS = {"User-Agent": USER_AGENT}


def parse_iadb_csv(text: str) -> pd.DataFrame:
    """Parse a one-series database CSV into date and value."""
    if not text.lstrip().startswith("DATE"):
        raise ValueError("Bank of England database did not return CSV")
    frame = pd.read_csv(io.StringIO(text))
    frame.columns = ["date", "value"]
    frame["date"] = pd.to_datetime(frame["date"], format="%d %b %Y").dt.date
    return frame.dropna().reset_index(drop=True)


def download_series(code: str, start: str = "01/Jan/1975") -> pd.DataFrame:
    return parse_iadb_csv(fetch(IADB_URL.format(code=code, start=start), headers=HEADERS).text)


def parse_spot_rows(rows: Iterable[tuple], maturities: tuple = (2, 10)) -> pd.DataFrame:
    """Parse the rows of a 'spot curve' sheet into date and one column per maturity in years."""
    columns: dict[float, int] = {}
    records = []
    for row in rows:
        if row and row[0] == "years:":
            columns = {float(v): i for i, v in enumerate(row) if isinstance(v, (int, float))}
        elif columns and row and isinstance(row[0], dt.datetime):
            values = [row[columns[float(m)]] for m in maturities]
            if all(isinstance(v, (int, float)) for v in values):
                records.append([row[0].date(), *values])
    return pd.DataFrame(records, columns=["date", *[f"gilt_{m}y" for m in maturities]])


def download_gilt_curve(archive: str = CURVE_LATEST) -> pd.DataFrame:
    """Zero-coupon (spot) nominal gilt yields at 2 and 10 years, in per cent."""
    content = fetch(CURVE_URL.format(name=archive), headers=HEADERS).content
    frames = []
    with zipfile.ZipFile(io.BytesIO(content)) as zipped:
        for name in zipped.namelist():
            if "Nominal" not in name:
                continue
            book = openpyxl.load_workbook(io.BytesIO(zipped.read(name)), read_only=True)
            # The sheet is "4. spot curve" or "4. nominal spot curve", depending on the file.
            sheet = next(s for s in book.sheetnames if s.startswith("4.") and "spot" in s)
            frames.append(parse_spot_rows(book[sheet].iter_rows(values_only=True)))
    if not frames:
        raise ValueError(f"{archive}: no nominal curve workbook found")
    return pd.concat(frames).sort_values("date").reset_index(drop=True)
