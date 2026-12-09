"""Strategy and benchmark measures from a daily equity curve."""

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def daily_returns(equity: pd.Series) -> pd.Series:
    return equity.pct_change().dropna()


def measures(equity: pd.Series, invested: pd.Series | None = None) -> dict:
    """CAGR, Sharpe ratio (no risk-free rate), maximum drawdown and share of days invested."""
    returns = daily_returns(equity)
    years = len(returns) / TRADING_DAYS
    growth = float(equity.iloc[-1] / equity.iloc[0])
    volatility = float(returns.std())
    out = {
        "cagr": growth ** (1 / years) - 1 if years > 0 and growth > 0 else float("nan"),
        "sharpe": float(returns.mean() / volatility * np.sqrt(TRADING_DAYS)) if volatility else 0.0,
        "max_drawdown": float((equity / equity.cummax() - 1).min()),
        "total_growth": growth,
    }
    if invested is not None:
        out["share_invested"] = float(invested.mean())
    return out


def trade_summary(trades: pd.DataFrame, traded_value: float, equity: pd.Series) -> dict:
    """Hit rate and yearly turnover (traded value against average equity)."""
    years = max(len(equity) / TRADING_DAYS, 1e-9)
    if trades.empty:
        return {"trades": 0, "hit_rate": float("nan"), "turnover": 0.0}
    return {
        "trades": len(trades),
        "hit_rate": float((trades["net_return"] > 0).mean()),
        "turnover": float(traded_value / equity.mean() / years),
    }


def benchmark(prices: pd.Series, start: str, end: str) -> pd.Series:
    """The benchmark's total-return curve over the same dates, starting at 1."""
    rows = prices[(prices.index >= pd.Timestamp(start)) & (prices.index <= pd.Timestamp(end))]
    return rows / rows.iloc[0]
