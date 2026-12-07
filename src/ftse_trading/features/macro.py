"""Macro and market features, one row per publication date.

Changes are computed along each series' own observations, then every row is keyed by the date it
became public. A (stock, date) row takes the latest row published on or before that date.
"""

import numpy as np
import pandas as pd

# series -> (level description, {suffix: number of observations})
MACRO_SERIES = {
    "bank_rate": ("Bank of England Bank Rate", {"chg_20": 20, "chg_60": 60, "chg_250": 250}),
    "sonia": ("SONIA overnight rate", {"chg_20": 20}),
    "gilt_2y": ("2-year gilt yield", {"chg_20": 20, "chg_60": 60}),
    "gilt_10y": ("10-year gilt yield", {"chg_20": 20, "chg_60": 60}),
    "us_dgs2": ("US 2-year Treasury yield", {"chg_20": 20}),
    "us_dgs10": ("US 10-year Treasury yield", {"chg_20": 20}),
    "cpi_annual": ("UK CPI annual rate", {"chg_3": 3, "chg_12": 12}),
}
# ticker -> (prefix, description, growth windows, volatility window)
MARKETS = {
    "^FTAS": ("ftas", "FTSE All-Share", [1, 5, 20, 60, 250], 20),
    "^FTSE": ("ftse100", "FTSE 100", [20], None),
    "^FTMC": ("ftse250", "FTSE 250", [20], None),
    "^GSPC": ("sp500", "S&P 500", [1, 5, 20], 20),
    "^VIX": ("vix", "VIX", [5], None),
    "BZ=F": ("brent", "Brent oil", [5, 20], None),
    "GC=F": ("gold", "Gold", [5, 20], None),
    "GBPUSD=X": ("gbpusd", "Sterling against the dollar", [5, 20], None),
}
REGIME_CHANGE = 0.25
REGIME_OBSERVATIONS = 125

DERIVED = {
    "gilt_slope_2s10s": "10-year minus 2-year gilt yield",
    "gilt_slope_chg_20": "Change in the 2s10s slope over 20 publication days",
    "gilt_slope_chg_60": "Change in the 2s10s slope over 60 publication days",
    "us_slope_2s10s": "US 10-year minus 2-year yield",
    "uk_us_10y_spread": "10-year gilt yield minus US 10-year yield",
    "sonia_minus_bank_rate": "SONIA minus Bank Rate (money market pressure)",
    "gilt_2y_minus_bank_rate": "2-year gilt yield minus Bank Rate (expected rate path)",
    "real_bank_rate": "Bank Rate minus CPI",
    "real_gilt_2y": "2-year gilt yield minus CPI",
    "real_gilt_10y": "10-year gilt yield minus CPI",
    "ftas_drawdown_250": "FTSE All-Share against its 250-day high, minus 1",
    "ftse250_vs_ftse100_20d": "FTSE 250 minus FTSE 100 20-day return (domestic against global)",
}
COURSE_PREFIXES = ("sp500", "vix", "brent", "gold", "gbpusd", "us_")


def _descriptions() -> dict[str, str]:
    names: dict[str, str] = {}
    for series, (label, changes) in MACRO_SERIES.items():
        names[series] = f"{label}, latest published value"
        for suffix, n in changes.items():
            names[f"{series}_{suffix}"] = f"{label}, change over {n} observations"
    for prefix, label, windows, volatility in MARKETS.values():
        for n in windows:
            names[f"{prefix}_growth_{n}d"] = f"{label}, return over {n} days"
        if volatility:
            names[f"{prefix}_vol_{volatility}d"] = (
                f"{label}, daily volatility over {volatility} days"
            )
    names["vix_level"] = "VIX level"
    return {**names, **DERIVED}


DESCRIPTIONS = _descriptions()
NUMERIC = list(DESCRIPTIONS)
REGIME = "rate_regime"  # 1 rising, -1 falling, 0 on hold


def _keyed(published: pd.Series, columns: dict[str, pd.Series]) -> pd.DataFrame:
    """Index by publication date. Rows arrive in observation order, so the last one wins."""
    out = pd.DataFrame(columns)
    out.index = pd.to_datetime(published)
    return out[~out.index.duplicated(keep="last")]


def macro_features(macro: pd.DataFrame, market: pd.DataFrame) -> pd.DataFrame:
    """Wide table with one row per publication date, from gold_macro and gold_market_daily."""
    parts = []
    for series, (_, changes) in MACRO_SERIES.items():
        rows = macro[macro["series"] == series].sort_values("date").reset_index(drop=True)
        value = rows["value"]
        columns = {series: value}
        for suffix, n in changes.items():
            columns[f"{series}_{suffix}"] = value - value.shift(n)
        if series == "bank_rate":
            change = value - value.shift(REGIME_OBSERVATIONS)
            columns[REGIME] = np.sign(change).where(change.abs() >= REGIME_CHANGE, 0.0)
        parts.append(_keyed(rows["published_date"], columns))

    for ticker, (prefix, _, windows, volatility) in MARKETS.items():
        rows = market[market["ticker"] == ticker].sort_values("date").reset_index(drop=True)
        close = rows["close"]
        columns = {f"{prefix}_growth_{n}d": close / close.shift(n) - 1 for n in windows}
        if volatility:
            columns[f"{prefix}_vol_{volatility}d"] = close.pct_change().rolling(volatility).std()
        if prefix == "vix":
            columns["vix_level"] = close
        if prefix == "ftas":
            columns["ftas_drawdown_250"] = close / close.rolling(250, min_periods=120).max() - 1
        parts.append(_keyed(rows["published_date"], columns))

    # Forward fill: on each date every column shows the latest value published so far.
    wide = pd.concat(parts, axis=1, sort=True).ffill()
    wide["gilt_slope_2s10s"] = wide["gilt_10y"] - wide["gilt_2y"]
    for n in [20, 60]:
        wide[f"gilt_slope_chg_{n}"] = wide["gilt_slope_2s10s"].diff(n)
    wide["us_slope_2s10s"] = wide["us_dgs10"] - wide["us_dgs2"]
    wide["uk_us_10y_spread"] = wide["gilt_10y"] - wide["us_dgs10"]
    wide["sonia_minus_bank_rate"] = wide["sonia"] - wide["bank_rate"]
    wide["gilt_2y_minus_bank_rate"] = wide["gilt_2y"] - wide["bank_rate"]
    wide["real_bank_rate"] = wide["bank_rate"] - wide["cpi_annual"]
    wide["real_gilt_2y"] = wide["gilt_2y"] - wide["cpi_annual"]
    wide["real_gilt_10y"] = wide["gilt_10y"] - wide["cpi_annual"]
    wide["ftse250_vs_ftse100_20d"] = wide["ftse250_growth_20d"] - wide["ftse100_growth_20d"]

    wide = wide[NUMERIC + [REGIME]].astype(float)
    wide.index.name = "published_date"
    out = wide.reset_index()
    out["published_date"] = out["published_date"].dt.date
    out.insert(0, "market", "UK")
    return out
