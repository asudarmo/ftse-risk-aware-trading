"""Macro series with the date each value became public (`published_date`)."""

import datetime as dt

import pandas as pd

from ftse_trading.data import boe, fred, ons
from ftse_trading.data.common import fetch

CPI_ANNUAL = "/economy/inflationandpriceindices/timeseries/d7g7/mm23"
CPI_RELEASE_DATES_FROM = dt.date(2016, 1, 1)
FRED_SERIES = {"DGS2": "us_dgs2", "DGS10": "us_dgs10"}
START = dt.date(2003, 1, 1)
COLUMNS = ["series", "date", "value", "published_date"]


# Weekdays from the observation date until a live run, after the London close, can see the value.
LAG_DAYS = {
    "bank_rate": 1,
    "sonia": 2,
    "gilt_2y": 1,
    "gilt_10y": 1,
    "us_dgs2": 2,
    "us_dgs10": 2,
}


def lagged(dates: pd.Series, days: int) -> pd.Series:
    """`days` weekdays later. An as-of join on trading days then handles holidays."""
    return (pd.to_datetime(dates) + pd.offsets.BDay(days)).dt.date


def _long(frame: pd.DataFrame, series: str, value: str) -> pd.DataFrame:
    out = pd.DataFrame({"series": series, "date": frame["date"], "value": frame[value]})
    out["published_date"] = lagged(out["date"], LAG_DAYS[series])
    return out[out["date"] >= START]


def end_of_following_month(month: dt.date) -> dt.date:
    return (pd.Timestamp(month) + pd.offsets.MonthEnd(2)).date()


def release_of(payload: dict) -> tuple[dt.date, dt.date]:
    """(London release date, latest month) of one snapshot of a series.

    The timestamp in the `versions` list is when a snapshot was replaced, so it is not used.
    """
    released = pd.Timestamp(payload["description"]["releaseDate"]).tz_convert("Europe/London")
    return released.date(), ons.parse_months(payload)["month"].max()


def cpi_published_dates(
    months: pd.DataFrame, releases: list[tuple[dt.date, dt.date]]
) -> pd.DataFrame:
    """Add published_date to monthly CPI.

    `releases` is (release date, latest month in that release). Months from 2016 take the first
    release that contains them. Earlier months, and any month without a known release, take the end
    of the following month.
    """
    ordered = sorted(releases)

    def published(month: dt.date) -> dt.date:
        if month >= CPI_RELEASE_DATES_FROM:
            for released, latest in ordered:
                if latest >= month:
                    return released
        return end_of_following_month(month)

    return pd.DataFrame(
        {
            "series": "cpi_annual",
            "date": months["month"],
            "value": months["value"],
            "published_date": months["month"].map(published),
        }
    )


def download_cpi(last_months: int | None = None) -> pd.DataFrame:
    """CPI annual rate (D7G7). With `last_months`, only the snapshots needed for those are read."""
    current = fetch(f"{ons.BASE}{CPI_ANNUAL}/data", headers=ons.HEADERS).json()
    months = ons.parse_months(current)
    versions = ons.parse_versions(current).sort_values("replaced_at")
    versions = versions[versions["replaced_at"].dt.date >= CPI_RELEASE_DATES_FROM]
    if last_months:
        # A few extra snapshots, so the first release of the oldest month is certainly included.
        versions = versions.tail(last_months + 4)
    releases = [release_of(current)]
    for uri in versions["uri"]:
        releases.append(release_of(fetch(f"{ons.BASE}{uri}/data", headers=ons.HEADERS).json()))
    out = cpi_published_dates(months[months["month"] >= START], releases)
    return out.tail(last_months) if last_months else out


def download_gilts(daily: bool, days: int) -> pd.DataFrame:
    curve = boe.download_gilt_curve(boe.CURVE_LATEST)
    # Early in a month the current-month file is too short, so the history file is needed too.
    if not daily or len(curve) < days:
        history = boe.download_gilt_curve(boe.CURVE_HISTORY)
        curve = pd.concat([history, curve]).drop_duplicates("date", keep="last")
    return curve.sort_values("date")


def download_macro(daily: bool = False, days: int = 10) -> pd.DataFrame:
    """All macro series in long form. Daily mode keeps the latest `days` observations of each."""
    frames = [
        _long(boe.download_series("IUDBEDR"), "bank_rate", "value"),
        _long(boe.download_series("IUDSOIA"), "sonia", "value"),
    ]
    gilts = download_gilts(daily, days)
    for column in ["gilt_2y", "gilt_10y"]:
        frames.append(_long(gilts, column, column))
    for code, name in FRED_SERIES.items():
        frames.append(_long(fred.download_fred(code), name, "value"))
    if daily:
        frames = [f.sort_values("date").tail(days) for f in frames]
    frames.append(download_cpi(last_months=days if daily else None))
    return pd.concat(frames, ignore_index=True)[COLUMNS]
