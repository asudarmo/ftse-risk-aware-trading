"""The feature sets (TO_PREDICT, NUMERIC, DUMMIES) and the columns derived when assembling them."""

import pandas as pd

from ftse_trading.data.universe import SECTORS
from ftse_trading.features import cross, macro, stock, targets

TO_PREDICT = list(targets.TO_PREDICT)


def slug(name: str) -> str:
    return name.lower().replace(",", "").replace(" ", "_")


SECTOR_DUMMIES = {f"sector_{slug(s)}": f"1 if the stock is in {s}" for s in SECTORS}
SECTOR_RATE = {
    f"rate_chg_x_{slug(s)}": f"Bank Rate change over 60 observations, for {s} stocks only"
    for s in SECTORS
}
GILT_RATE = {
    f"gilt_chg_x_{slug(s)}": f"2-year gilt yield change over 20 observations, for {s} stocks only"
    for s in SECTORS
}
DATE_DUMMIES = {
    **{f"month_{m}": f"1 in calendar month {m}" for m in range(1, 13)},
    **{f"weekday_{d}": f"1 on weekday {d} (0 is Monday)" for d in range(5)},
}
REGIME_DUMMIES = {
    "regime_rising": "1 if Bank Rate rose by at least 0.25 points over about six months",
    "regime_falling": "1 if Bank Rate fell by at least 0.25 points over about six months",
    "regime_hold": "1 otherwise",
}

NUMERIC = stock.NUMERIC + list(cross.NUMERIC) + macro.NUMERIC + list(SECTOR_RATE) + list(GILT_RATE)
DUMMIES = stock.CANDLE_COLUMNS + list(DATE_DUMMIES) + list(REGIME_DUMMIES) + list(SECTOR_DUMMIES)
FEATURES = NUMERIC + DUMMIES

# Everything beyond the course's feature types (price indicators, candles, growth, US macro, dates).
NEW_FEATURES = (
    list(stock.NEW_NUMERIC)
    + list(cross.NUMERIC)
    + [n for n in macro.NUMERIC if not n.startswith(macro.COURSE_PREFIXES)]
    + list(REGIME_DUMMIES)
    + list(SECTOR_DUMMIES)
    + list(SECTOR_RATE)
    + list(GILT_RATE)
)


def add_derived(frame: pd.DataFrame) -> pd.DataFrame:
    """Date, sector and regime dummies and the sector by rate interactions.

    Applied after the as-of join, both locally and on Databricks. Needs date, sector, rate_regime,
    bank_rate_chg_60 and gilt_2y_chg_20.
    """
    dates = pd.to_datetime(frame["date"])
    new = {}
    for month in range(1, 13):
        new[f"month_{month}"] = (dates.dt.month == month).astype("int8")
    for day in range(5):
        new[f"weekday_{day}"] = (dates.dt.day_of_week == day).astype("int8")
    for name, value in [("rising", 1), ("falling", -1), ("hold", 0)]:
        new[f"regime_{name}"] = (frame[macro.REGIME] == value).astype("int8")
    for sector in SECTORS:
        member = (frame["sector"] == sector).astype("int8")
        new[f"sector_{slug(sector)}"] = member
        new[f"rate_chg_x_{slug(sector)}"] = frame["bank_rate_chg_60"] * member
        new[f"gilt_chg_x_{slug(sector)}"] = frame["gilt_2y_chg_20"] * member
    return pd.concat([frame, pd.DataFrame(new, index=frame.index)], axis=1)


def descriptions() -> dict[str, dict[str, str]]:
    """Every feature and target with its description, grouped for the data dictionary."""
    macro_course = {
        k: v for k, v in macro.DESCRIPTIONS.items() if k.startswith(macro.COURSE_PREFIXES)
    }
    macro_new = {k: v for k, v in macro.DESCRIPTIONS.items() if k not in macro_course}
    return {
        "Targets (TO_PREDICT)": targets.TO_PREDICT,
        "Other columns of the targets table (never features)": targets.OTHER_COLUMNS,
        "Course price features": stock.COURSE_NUMERIC,
        "Course candlestick patterns (1 bullish, -1 bearish, 0 none)": {
            c: f"TA-Lib pattern {c.upper()}" for c in stock.CANDLE_COLUMNS
        },
        "Course macro and market features": macro_course,
        "Course date dummies": DATE_DUMMIES,
        "New: price, risk, volume and index-relative": stock.NEW_NUMERIC,
        "New: sector-relative and cross-sectional": cross.NUMERIC,
        "New: UK rates, gilt curve, inflation and UK markets": macro_new,
        "New: rate regime": REGIME_DUMMIES,
        "New: sector": SECTOR_DUMMIES,
        "New: sector by rate change": {**SECTOR_RATE, **GILT_RATE},
    }
