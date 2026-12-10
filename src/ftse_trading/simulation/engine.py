"""Exact day-by-day simulation with reinvestment and costs.

Everything trades at a close, one day after the signal. Dividend-adjusted closes are used, so
dividends are reinvested in the stock. A purchase costs 0.5% stamp duty plus 0.1% for spread and
commission. A sale costs 0.1%, so a round trip costs 0.7%. Stops look at closes only and sell at the
next close. Cash earns nothing.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ftse_trading.risk import sizing

STAMP_DUTY = 0.005
SPREAD_AND_COMMISSION = 0.001  # each way
BUY_COST = STAMP_DUTY + SPREAD_AND_COMMISSION
SELL_COST = SPREAD_AND_COMMISSION
STOP_LEVEL = 0.10


@dataclass(frozen=True)
class Rules:
    """How a strategy picks, holds and sizes positions."""

    k: int = 5  # at most this many positions
    hold_rank: int = 20  # keep a holding until it falls below this rank
    every: int = 20  # trading days between decisions
    threshold: float | None = None  # sim2: buy only scores at or above this
    stop: bool = False  # sell when a close is 10% below the purchase close
    avoid_top_decile: bool = False  # skip the riskiest tenth by expected loss
    target_loss: float | None = None  # size down above this expected loss
    exposure_rising: float = 1.0  # share of the normal size while Bank Rate is rising


@dataclass
class Result:
    equity: pd.Series
    trades: pd.DataFrame
    traded_value: float
    invested: pd.Series
    holdings: pd.DataFrame | None = None  # open positions after the last close
    sells: pd.DataFrame | None = None  # orders for the next close: ticker and reason
    buys: pd.DataFrame | None = None  # orders for the next close: ticker and weight


def _decide(
    score: np.ndarray, el: np.ndarray, held: np.ndarray, rules: Rules, exposure: float
) -> tuple[np.ndarray, np.ndarray]:
    """Names to sell and names to buy (with weights) from one day's scores."""
    n = len(score)
    usable = ~np.isnan(score)
    if not usable.any():  # no scores today (a missed run): change nothing
        return np.zeros(n, dtype=bool), np.zeros(n)
    if rules.threshold is not None:
        usable &= score >= rules.threshold
    ranked = np.full(n, np.inf)
    order = np.argsort(-np.where(usable, score, -np.inf))
    ranked[order[: usable.sum()]] = np.arange(usable.sum())
    keep = held & (ranked < rules.hold_rank)
    if exposure <= 0:
        keep[:] = False
    weights = np.zeros(n)
    candidates = usable.copy()
    if rules.avoid_top_decile:
        known = ~np.isnan(el) & usable
        if known.any():
            candidates &= el < np.nanquantile(el[known], 0.9)
            candidates &= ~np.isnan(el)
    free = rules.k - int(keep.sum())
    if exposure > 0 and free > 0:
        for i in order:
            if free == 0 or not usable[i]:
                break
            if candidates[i] and not held[i]:
                if rules.target_loss is None:
                    weights[i] = exposure / rules.k
                else:
                    weights[i] = exposure * float(
                        sizing.weights(np.array([el[i]]), rules.target_loss, 1 / rules.k, 1.0)[0]
                    )
                free -= 1
    return held & ~keep, weights


def simulate(
    prices: pd.DataFrame,
    scores: pd.DataFrame,
    losses: pd.DataFrame,
    rules: Rules,
    start: str,
    end: str,
    rising: pd.Series,
    liquidate: bool = True,
) -> Result:
    """Run one strategy over [start, end].

    `prices` holds dividend-adjusted closes (dates by tickers). `scores` and `losses` hold the
    signal and the expected loss on the same grid. `rising` is 1 on dates when Bank Rate was rising.
    With `liquidate` false the positions stay open, and the result lists the orders decided at the
    last close, for the paper portfolio.
    """
    dates = prices.index[
        (prices.index >= pd.Timestamp(start)) & (prices.index <= pd.Timestamp(end))
    ]
    px = prices.loc[dates].ffill(limit=10).to_numpy(dtype=float)
    sc = scores.reindex(index=dates, columns=prices.columns).to_numpy(dtype=float)
    el = losses.reindex(index=dates, columns=prices.columns).to_numpy(dtype=float)
    flag = rising.reindex(dates).fillna(0).to_numpy(dtype=float)
    n_days, n_names = px.shape
    cash = 1.0
    shares = np.zeros(n_names)
    entry_price = np.zeros(n_names)
    entry_day = np.zeros(n_names, dtype=int)
    pending_sell = np.zeros(n_names, dtype=bool)
    pending_buy = np.zeros(n_names)
    reason_stop = np.zeros(n_names, dtype=bool)
    equity = np.zeros(n_days)
    invested = np.zeros(n_days)
    traded = 0.0
    trades = []

    def sell(i: int, day: int, reason: str) -> None:
        nonlocal cash, traded
        proceeds = shares[i] * px[day, i] * (1 - SELL_COST)
        cash += proceeds
        traded += shares[i] * px[day, i]
        trades.append(
            {
                "ticker": prices.columns[i],
                "entry_date": dates[entry_day[i]],
                "exit_date": dates[day],
                "net_return": proceeds / (shares[i] * entry_price[i] * (1 + BUY_COST)) - 1,
                "reason": reason,
                "rising_at_entry": flag[entry_day[i]],
            }
        )
        shares[i] = 0.0
        reason_stop[i] = False

    for day in range(n_days):
        price = np.nan_to_num(px[day], nan=0.0)
        # Orders decided at the previous close are filled at this close.
        for i in np.flatnonzero(pending_sell & (shares > 0)):
            sell(i, day, "stop" if reason_stop[i] else "rank")
        pending_sell[:] = False
        total = cash + float((shares * price).sum())
        for i in np.flatnonzero(pending_buy > 0):
            if price[i] <= 0:
                continue
            spend = min(pending_buy[i] * total, cash)
            if spend <= 0:
                continue
            shares[i] = spend / (price[i] * (1 + BUY_COST))
            entry_price[i], entry_day[i] = price[i], day
            cash -= spend
            traded += spend / (1 + BUY_COST)
        pending_buy[:] = 0.0
        total = cash + float((shares * price).sum())
        equity[day] = total
        invested[day] = 1 - cash / total if total > 0 else 0.0
        held = shares > 0
        if rules.stop:
            hit = held & (price > 0) & (price <= entry_price * (1 - STOP_LEVEL))
            pending_sell |= hit
            reason_stop |= hit
        if day % rules.every == 0 and (day < n_days - 1 or not liquidate):
            exposure = rules.exposure_rising if flag[day] == 1 else 1.0
            drop, buy = _decide(sc[day], el[day], held & ~pending_sell, rules, exposure)
            pending_sell |= drop
            pending_buy = buy
    names = prices.columns
    held_now = np.flatnonzero(shares > 0)
    holdings = pd.DataFrame(
        {
            "ticker": names[held_now],
            "entry_date": dates[entry_day[held_now]],
            "entry_price": entry_price[held_now],
        }
    )
    sells = pd.DataFrame(
        {
            "ticker": names[np.flatnonzero(pending_sell & (shares > 0))],
            "reason": [
                "stop" if reason_stop[i] else "rank"
                for i in np.flatnonzero(pending_sell & (shares > 0))
            ],
        }
    )
    buy_at = np.flatnonzero(pending_buy > 0)
    buys = pd.DataFrame({"ticker": names[buy_at], "weight": pending_buy[buy_at]})
    if liquidate:
        for i in np.flatnonzero(shares > 0):
            sell(i, n_days - 1, "end")
        equity[-1] = cash
    index = pd.DatetimeIndex(dates)
    return Result(
        pd.Series(equity, index=index),
        pd.DataFrame(trades),
        traded,
        pd.Series(invested, index=index),
        holdings,
        sells,
        buys,
    )
