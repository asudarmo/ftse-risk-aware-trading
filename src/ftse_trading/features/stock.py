"""Per-stock features. Every value uses only rows up to its own date.

Dividends are reinvested from the first row forwards (see `_adjusted`), not backwards from the
latest close as in gold `adj_close`, so a later dividend cannot change an earlier feature. A series
is split where more than 10 calendar days are missing, so that no window runs across a gap.
This module imports nothing else from the package, so it can be sent to Spark workers.
"""

import numpy as np
import pandas as pd
import talib

GAP_DAYS = 10
GROWTH_WINDOWS = [1, 5, 10, 20, 60, 120, 250]
RELATIVE_WINDOWS = [5, 20, 60, 250]
CANDLES = sorted(talib.get_function_groups()["Pattern Recognition"])
CANDLE_COLUMNS = [name.lower() for name in CANDLES]

COURSE_NUMERIC = {
    **{f"growth_{n}d": f"Total return over the last {n} trading days" for n in GROWTH_WINDOWS},
    "adx": "TA-Lib average directional index, 14 days",
    "adxr": "TA-Lib average directional index rating",
    "apo_pct": "TA-Lib absolute price oscillator divided by price",
    "aroon_up": "TA-Lib Aroon up, 14 days",
    "aroon_down": "TA-Lib Aroon down, 14 days",
    "aroonosc": "TA-Lib Aroon oscillator",
    "bop": "TA-Lib balance of power",
    "cci": "TA-Lib commodity channel index",
    "cmo": "TA-Lib Chande momentum oscillator",
    "dx": "TA-Lib directional movement index",
    "macd_pct": "MACD line divided by price",
    "macd_signal_pct": "MACD signal line divided by price",
    "macd_hist_pct": "MACD histogram divided by price",
    "mfi": "TA-Lib money flow index (price and volume)",
    "minus_di": "TA-Lib minus directional indicator",
    "plus_di": "TA-Lib plus directional indicator",
    "ppo": "TA-Lib percentage price oscillator",
    "rsi": "TA-Lib relative strength index, 14 days",
    "stoch_k": "TA-Lib slow stochastic K",
    "stoch_d": "TA-Lib slow stochastic D",
    "stochrsi_k": "TA-Lib stochastic RSI K",
    "trix": "TA-Lib TRIX, 30 days",
    "ultosc": "TA-Lib ultimate oscillator",
    "willr": "TA-Lib Williams percentage R",
    "natr": "TA-Lib normalised average true range (per cent of price)",
    "true_range_pct": "True range of the day divided by price",
    "vol_20d": "Standard deviation of daily returns, 20 days",
    "vol_60d": "Standard deviation of daily returns, 60 days",
    "adosc_pct": "Chaikin A/D oscillator divided by 20-day average volume",
    "sma20_gap": "Price over its 20-day average, minus 1",
    "sma50_gap": "Price over its 50-day average, minus 1",
    "sma200_gap": "Price over its 200-day average, minus 1",
    "bb_position": "Position inside the 20-day Bollinger bands (0 lower, 1 upper)",
    "bb_width": "Bollinger band width divided by the middle band",
}

NEW_NUMERIC = {
    "dist_52w_high": "Price against its highest close of the last 250 days, minus 1",
    "dist_52w_low": "Price against its lowest close of the last 250 days, minus 1",
    "max_drawdown_60d": "Worst fall from a running peak within the last 60 days",
    "downside_vol_60d": "Root mean square of negative daily returns, 60 days",
    "worst_day_60d": "Lowest daily return of the last 60 days",
    "vol_ratio_20_250": "20-day volatility divided by 250-day volatility",
    "volume_ratio_20d": "Volume divided by its 20-day average",
    "volume_ratio_5_60": "5-day average volume divided by 60-day average volume",
    "volume_shock": "Volume z-score against the last 60 days",
    "beta_250d": "Beta of daily price returns to the FTSE All-Share, 250 days",
    "corr_ftas_250d": "Correlation of daily price returns with the FTSE All-Share, 250 days",
    "idio_vol_250d": "Volatility not explained by the FTSE All-Share, 250 days",
    **{
        f"rel_ftas_{n}d": f"{n}-day price return minus the FTSE All-Share price return"
        for n in RELATIVE_WINDOWS
    },
}

NUMERIC = list(COURSE_NUMERIC) + list(NEW_NUMERIC)


def _drawdown(close: np.ndarray) -> float:
    return float((close / np.maximum.accumulate(close) - 1).min())


def _segment(frame: pd.DataFrame) -> pd.DataFrame:
    """Features for one unbroken stretch. Needs adjusted columns o, h, l, c, v and market data."""
    o, h, low, c, v = (frame[k].to_numpy(dtype=float) for k in ["o", "h", "l", "c", "v"])
    price = pd.Series(c, index=frame.index)
    volume = pd.Series(v, index=frame.index)
    returns = price.pct_change(fill_method=None)
    out = pd.DataFrame(index=frame.index)

    for n in GROWTH_WINDOWS:
        out[f"growth_{n}d"] = price / price.shift(n) - 1
    out["adx"] = talib.ADX(h, low, c)
    out["adxr"] = talib.ADXR(h, low, c)
    out["apo_pct"] = talib.APO(c) / c
    out["aroon_down"], out["aroon_up"] = talib.AROON(h, low)
    out["aroonosc"] = talib.AROONOSC(h, low)
    out["bop"] = talib.BOP(o, h, low, c)
    out["cci"] = talib.CCI(h, low, c)
    out["cmo"] = talib.CMO(c)
    out["dx"] = talib.DX(h, low, c)
    macd, signal, hist = talib.MACD(c)
    out["macd_pct"], out["macd_signal_pct"], out["macd_hist_pct"] = macd / c, signal / c, hist / c
    out["mfi"] = talib.MFI(h, low, c, v)
    out["minus_di"] = talib.MINUS_DI(h, low, c)
    out["plus_di"] = talib.PLUS_DI(h, low, c)
    out["ppo"] = talib.PPO(c)
    out["rsi"] = talib.RSI(c)
    out["stoch_k"], out["stoch_d"] = talib.STOCH(h, low, c)
    out["stochrsi_k"] = talib.STOCHRSI(c)[0]
    out["trix"] = talib.TRIX(c)
    out["ultosc"] = talib.ULTOSC(h, low, c)
    out["willr"] = talib.WILLR(h, low, c)
    out["natr"] = talib.NATR(h, low, c)
    out["true_range_pct"] = talib.TRANGE(h, low, c) / c
    out["vol_20d"] = returns.rolling(20).std()
    out["vol_60d"] = returns.rolling(60).std()
    out["adosc_pct"] = talib.ADOSC(h, low, c, v) / volume.rolling(20).mean()
    for n in [20, 50, 200]:
        out[f"sma{n}_gap"] = price / price.rolling(n).mean() - 1
    upper, middle, lower = talib.BBANDS(c, timeperiod=20)
    out["bb_position"] = (c - lower) / np.where(upper > lower, upper - lower, np.nan)
    out["bb_width"] = (upper - lower) / middle

    out["dist_52w_high"] = price / price.rolling(250, min_periods=120).max() - 1
    out["dist_52w_low"] = price / price.rolling(250, min_periods=120).min() - 1
    out["max_drawdown_60d"] = price.rolling(60).apply(_drawdown, raw=True)
    out["downside_vol_60d"] = np.sqrt((returns.clip(upper=0) ** 2).rolling(60).mean())
    out["worst_day_60d"] = returns.rolling(60).min()
    out["vol_ratio_20_250"] = out["vol_20d"] / returns.rolling(250, min_periods=120).std()
    out["volume_ratio_20d"] = volume / volume.rolling(20).mean()
    out["volume_ratio_5_60"] = volume.rolling(5).mean() / volume.rolling(60).mean()
    out["volume_shock"] = (volume - volume.rolling(60).mean()) / volume.rolling(60).std()

    stock = frame["price_close"].pct_change(fill_method=None)
    market = frame["ftas_close"].pct_change(fill_method=None)
    window = {"window": 250, "min_periods": 120}
    variance = market.rolling(**window).var()
    out["beta_250d"] = stock.rolling(**window).cov(market) / variance
    out["corr_ftas_250d"] = stock.rolling(**window).corr(market)
    residual_share = (1 - out["corr_ftas_250d"] ** 2).clip(lower=0)
    out["idio_vol_250d"] = stock.rolling(**window).std() * np.sqrt(residual_share)
    for n in RELATIVE_WINDOWS:
        out[f"rel_ftas_{n}d"] = (frame["price_close"] / frame["price_close"].shift(n)) - (
            frame["ftas_close"] / frame["ftas_close"].shift(n)
        )

    patterns = {name.lower(): np.sign(getattr(talib, name)(o, h, low, c)) for name in CANDLES}
    return pd.concat([out, pd.DataFrame(patterns, index=frame.index)], axis=1)


def _adjusted(frame: pd.DataFrame) -> dict[str, pd.Series]:
    """Open, high, low and close with dividends reinvested, starting at 100 on the first row.

    Each value depends only on rows up to its date. Rounding removes floating-point noise, which
    would otherwise make or break ties after a split restates the history.
    """
    close = frame["close"].astype(float)
    factor = (1 + frame["dividends"].fillna(0.0) / close).cumprod()
    base = close.iloc[0]
    return {
        short: (frame[name] / base * 100 * factor).round(6)
        for short, name in [("o", "open"), ("h", "high"), ("l", "low"), ("c", "close")]
    }


def stock_features(prices: pd.DataFrame, ftas: pd.DataFrame) -> pd.DataFrame:
    """Features for one stock.

    `prices` holds gold rows (ticker, date, open, high, low, close, dividends, volume). `ftas` holds
    date and close of the FTSE All-Share.
    """
    frame = prices.sort_values("date").reset_index(drop=True)
    market = ftas.set_index(pd.to_datetime(ftas["date"]))["close"].sort_index()
    dates = pd.to_datetime(frame["date"])
    data = pd.DataFrame(
        {
            **_adjusted(frame),
            "v": frame["volume"].fillna(0.0),
            "price_close": frame["close"],
            "ftas_close": market.reindex(dates, method="ffill").to_numpy(),
        }
    )
    stretch = (dates.diff().dt.days > GAP_DAYS).cumsum()
    parts = [_segment(group) for _, group in data.groupby(stretch)]
    features = pd.concat(parts).replace([np.inf, -np.inf], np.nan).astype(float)
    return pd.concat([frame[["ticker", "date"]], features[NUMERIC + CANDLE_COLUMNS]], axis=1)
