"""Gold tables built from silver prices. Pandas only, shared by the local run and the pipeline."""

import pandas as pd

# Accumulating FTSE All-Share tracker: the total-return benchmark for simulations.
TOTAL_RETURN_BENCHMARK = "FTAL.L"
INDEX_TICKERS = ["^FTAS", "^FTSE", "^FTMC", TOTAL_RETURN_BENCHMARK]
# S&P 500, VIX, Brent, gold and sterling. Treated as known one trading day later.
US_TICKERS = ["^GSPC", "^VIX", "BZ=F", "GC=F", "GBPUSD=X", "GBPEUR=X"]
# Quote currencies other than pence, and the Yahoo pair that gives units of them per pound.
FX_TICKERS = {"USD": "GBPUSD=X", "EUR": "GBPEUR=X"}
MONEY_COLUMNS = ["open", "high", "low", "close", "adj_close", "dividends"]


def to_sterling(frame: pd.DataFrame, fx: pd.DataFrame, currency: str) -> pd.DataFrame:
    """Convert one stock's prices and dividends to pence.

    `fx` has date and close (units of `currency` per pound). Each row uses the last rate dated
    before it, which is what a live run holds after the London close. Rows with no earlier rate are
    removed.
    """
    out = frame.sort_values("date").reset_index(drop=True).copy()
    if currency == "GBp":
        return out
    if currency == "GBP":
        factor = pd.Series(100.0, index=out.index)
    else:
        left = pd.DataFrame({"date": pd.to_datetime(out["date"])})
        right = pd.DataFrame({"date": pd.to_datetime(fx["date"]), "rate": fx["close"]})
        right = right.dropna().sort_values("date")
        rates = pd.merge_asof(left, right, on="date", allow_exact_matches=False)["rate"]
        factor = 100.0 / rates
    for column in MONEY_COLUMNS:
        if column in out:
            out[column] = out[column] * factor.to_numpy()
    return out[factor.notna().to_numpy()].reset_index(drop=True)


def stock_days(frame: pd.DataFrame) -> pd.DataFrame:
    """One stock's silver prices with price and total returns, and a rebuilt adjusted close.

    Yahoo's adjusted close applies only about 1% of most London dividends (prices are in pence and
    its adjustment treats them as pounds), so it is replaced. Closes are already adjusted for
    splits. The new `adj_close` reinvests dividends and equals the close on the latest day.
    """
    out = frame.sort_values("date").reset_index(drop=True).copy()
    previous = out["close"].shift()
    dividends = out["dividends"].fillna(0.0) if "dividends" in out else 0.0
    out["price_return_1d"] = out["close"] / previous - 1
    out["return_1d"] = (out["close"] + dividends) / previous - 1
    if len(out):
        growth = (1 + out["return_1d"].fillna(0.0)).cumprod()
        out["adj_close"] = out["close"].iloc[-1] * growth / growth.iloc[-1]
    return out


def market_days(frame: pd.DataFrame, lagged: bool) -> pd.DataFrame:
    """One index or market ticker. US markets close after London, so they are public a day later.

    These are price levels (the FTSE indices exclude dividends).
    """
    out = frame.sort_values("date").reset_index(drop=True).copy()
    out["return_1d"] = out["close"] / out["close"].shift() - 1
    dates = pd.to_datetime(out["date"])
    out["published_date"] = (dates + pd.offsets.BDay(1) if lagged else dates).dt.date
    return out
