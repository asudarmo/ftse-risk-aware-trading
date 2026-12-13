"""The exact simulation and its measures. Synthetic prices only."""

import numpy as np
import pandas as pd
import pytest

from ftse_trading.simulation import engine, metrics

DAYS = pd.bdate_range("2020-01-01", periods=60)


def frame(values: dict) -> pd.DataFrame:
    return pd.DataFrame(values, index=DAYS)


def simulate(prices, score, rules, loss=None):
    loss = frame({c: 0.02 for c in prices}) if loss is None else loss
    rising = pd.Series(0.0, index=DAYS)
    return engine.simulate(
        prices, score, loss, rules, str(DAYS[0].date()), str(DAYS[-1].date()), rising
    )


def test_a_round_trip_on_flat_prices_costs_seven_tenths_of_a_percent():
    prices = frame({"A": 100.0, "B": 100.0})
    score = frame({"A": 0.9, "B": 0.1})
    result = simulate(prices, score, engine.Rules(k=1, every=1000))
    expected = 1 / (1 + engine.BUY_COST) * (1 - engine.SELL_COST)
    assert result.equity.iloc[-1] == pytest.approx(expected)
    assert result.trades["net_return"].iloc[0] == pytest.approx(expected - 1)
    assert (1 - expected) == pytest.approx(0.007, abs=1e-4)


def test_orders_fill_at_the_close_after_the_signal():
    prices = frame({"A": np.arange(100.0, 160.0)})
    score = frame({"A": 0.9})
    result = simulate(prices, score, engine.Rules(k=1, every=1000))
    assert result.trades["entry_date"].iloc[0] == DAYS[1]


def test_a_stop_sells_at_the_next_close_after_a_close_ten_percent_below_entry():
    path = np.r_[np.full(10, 100.0), 85.0, 80.0, np.full(48, 80.0), 80.0][:60]
    prices = frame({"A": path})
    score = frame({"A": 0.9})
    rules = engine.Rules(k=1, every=1000, stop=True)
    result = simulate(prices, score, rules)
    trade = result.trades.iloc[0]
    assert trade["reason"] == "stop" and trade["exit_date"] == DAYS[11]
    assert trade["net_return"] == pytest.approx(
        0.8 * (1 - engine.SELL_COST) / (1 + engine.BUY_COST) - 1
    )


def test_holdings_stay_while_ranked_inside_the_hold_group():
    prices = frame({"A": 100.0, "B": 100.0, "C": 100.0})
    first = np.where(np.arange(60) < 30, 0.9, 0.5)
    score = frame({"A": first, "B": 0.7, "C": 0.2})
    patient = simulate(prices, score, engine.Rules(k=1, hold_rank=2, every=5))
    eager = simulate(prices, score, engine.Rules(k=1, hold_rank=1, every=5))
    assert patient.traded_value < eager.traded_value


def test_threshold_rule_buys_nothing_when_no_score_reaches_it():
    prices = frame({"A": 100.0})
    result = simulate(prices, frame({"A": 0.4}), engine.Rules(k=1, threshold=0.6))
    assert result.trades.empty and result.equity.iloc[-1] == pytest.approx(1.0)


def test_expected_loss_cuts_size_and_the_riskiest_tenth_is_avoided():
    prices = frame({c: 100.0 for c in "ABCDEFGHIJ"})
    score = frame({c: 0.9 - 0.01 * i for i, c in enumerate("ABCDEFGHIJ")})
    loss = frame({c: 0.01 * (i + 1) for i, c in enumerate("ABCDEFGHIJ")})
    rules = engine.Rules(k=5, every=1000, avoid_top_decile=True, target_loss=0.02)
    result = simulate(prices, score, rules, loss)
    assert "J" not in set(result.trades["ticker"])
    assert result.invested.max() < 1.0  # weights fall short of fully invested


def test_measures_on_a_known_curve():
    equity = pd.Series([1.0, 1.1, 0.99, 1.2], index=DAYS[:4])
    out = metrics.measures(equity)
    assert out["max_drawdown"] == pytest.approx(0.99 / 1.1 - 1)
    assert out["total_growth"] == pytest.approx(1.2)


def test_exposure_matched_benchmark_scales_daily_returns():
    from ftse_trading.simulation import deepdive

    bench = pd.Series([1.0, 1.1, 1.21], index=DAYS[:3])
    out = deepdive.exposure_matched(bench, 0.5)
    assert out.tolist() == pytest.approx([1.0, 1.05, 1.05 * 1.05])


def test_vectorised_sim1_takes_the_top_k_every_20th_date_and_pays_the_round_trip_cost():
    from ftse_trading.models import evaluate
    from ftse_trading.simulation import vector

    dates = pd.bdate_range("2020-01-01", periods=40)
    rows = []
    for d in dates:
        for ticker, score, ret in [("A", 0.9, 0.10), ("B", 0.8, 0.02), ("C", 0.1, -0.5)]:
            rows.append((d, ticker, score, ret))
    frame = pd.DataFrame(rows, columns=["date", "ticker", "s", "fwd_total_return_20d"])
    cycles = vector.cycle_returns(frame, "s", k=2, every=20)
    assert list(cycles.index) == [dates[0], dates[20]]
    assert cycles.iloc[0] == pytest.approx(0.06 - evaluate.COST)
    summary = vector.measures(cycles)
    assert summary["cycles"] == 2 and summary["cycle_hit_rate"] == 1.0
