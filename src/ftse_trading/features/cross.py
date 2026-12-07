"""Features that compare a stock with the others on the same date. Pandas only."""

import pandas as pd

NUMERIC = {
    "rel_sector_20d": "20-day return minus the median of the stock's sector that day",
    "rel_sector_60d": "60-day return minus the median of the stock's sector that day",
    "sector_growth_20d": "Median 20-day return of the stock's sector that day",
    "rank_growth_20d": "Percentile rank of the 20-day return among all stocks that day",
    "rank_growth_250d": "Percentile rank of the 250-day return among all stocks that day",
    "rank_vol_60d": "Percentile rank of 60-day volatility among all stocks that day",
}


def cross_features_all(rows: pd.DataFrame) -> pd.DataFrame:
    """Comparisons for any number of dates, aligned with the input index.

    Needs date, sector, growth_20d, growth_60d, growth_250d and vol_60d for every stock.
    """
    by_sector = rows.groupby(["date", "sector"])
    out = pd.DataFrame(index=rows.index)
    out["sector_growth_20d"] = by_sector["growth_20d"].transform("median")
    out["rel_sector_20d"] = rows["growth_20d"] - out["sector_growth_20d"]
    out["rel_sector_60d"] = rows["growth_60d"] - by_sector["growth_60d"].transform("median")
    by_date = rows.groupby("date")
    for column, name in [
        ("growth_20d", "rank_growth_20d"),
        ("growth_250d", "rank_growth_250d"),
        ("vol_60d", "rank_vol_60d"),
    ]:
        out[name] = by_date[column].rank(pct=True)
    return out[list(NUMERIC)]
