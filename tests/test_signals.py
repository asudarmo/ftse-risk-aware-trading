"""Daily signals, monitoring and the Telegram message. Synthetic data only."""

import numpy as np
import pandas as pd
import pytest

from ftse_trading.monitoring import checks, telegram
from ftse_trading.signals import daily
from ftse_trading.simulation import engine

DAYS = pd.bdate_range("2026-01-05", periods=30)
NAMES = ["A.L", "B.L", "C.L", "D.L", "E.L", "F.L"]


def market() -> dict:
    prices = pd.DataFrame({n: 100.0 + i for i, n in enumerate(NAMES)}, index=DAYS)
    return {"prices": prices, "rising": pd.Series(0.0, index=DAYS)}


def history(days: int) -> pd.DataFrame:
    rows = []
    for day in DAYS[:days]:
        for i, name in enumerate(NAMES):
            rows.append(
                {
                    "date": day,
                    "ticker": name,
                    "probability": 0.9 - 0.1 * i,
                    "tail_probability": 0.1,
                    "expected_loss": 0.01 + 0.001 * i,
                }
            )
    return pd.DataFrame(rows)


def test_first_day_orders_buy_the_top_names_and_nothing_is_held_yet():
    rules = engine.Rules(k=3, every=20, stop=True, avoid_top_decile=True, target_loss=0.02)
    result = daily.replay(history(1), market(), rules)
    assert result.holdings.empty and len(result.sells) == 0
    assert set(result.buys["ticker"]) <= {"A.L", "B.L", "C.L"} and len(result.buys) >= 2


def test_next_day_the_paper_portfolio_holds_what_was_bought_and_costs_were_paid():
    rules = engine.Rules(k=3, every=20)
    result = daily.replay(history(2), market(), rules)
    assert set(result.holdings["ticker"]) == {"A.L", "B.L", "C.L"}
    assert result.equity.iloc[-1] == pytest.approx(1 - engine.BUY_COST, abs=0.003)


def test_signal_sheet_labels_buy_sell_and_hold():
    rules = engine.Rules(k=3, every=1, hold_rank=3)
    scores = history(3)
    swap = (scores["date"] == DAYS[2]) & scores["ticker"].isin(["A.L", "D.L"])
    scores.loc[swap, "probability"] = scores.loc[swap, "probability"].to_numpy()[::-1]
    result = daily.replay(scores, market(), rules)
    sheet = daily.signal_sheet(scores[scores["date"] == DAYS[2]], result, rules, rising=False)
    assert len(sheet) == len(NAMES)  # every stock is listed
    assert set(sheet["action"]) <= {"BUY", "SELL", "HOLD", "NONE"}
    assert sheet.loc[sheet["action"] == "SELL", "reason"].tolist() == ["rank"]


def test_every_stock_gets_a_reason_when_nothing_is_held():
    rules = engine.Rules(
        k=2, every=20, exposure_rising=0.0, avoid_top_decile=True, target_loss=0.02
    )
    today = history(1)
    rising_market = {**market(), "rising": pd.Series(1.0, index=DAYS)}
    result = daily.replay(today, rising_market, rules)
    filtered = daily.signal_sheet(today, result, rules, rising=True)
    assert set(filtered["reason"]) == {"no buy: rate filter"}
    open_rules = engine.Rules(k=2, every=20, avoid_top_decile=True, target_loss=0.02)
    result = daily.replay(today, market(), open_rules)
    sheet = daily.signal_sheet(today, result, open_rules, rising=False)
    reasons = sheet.set_index("ticker")["reason"]
    assert sheet["action"].tolist().count("BUY") == 2
    assert reasons["F.L"] == "no buy: riskiest tenth by expected loss"
    assert reasons["D.L"] == "no buy: outside the top 2"
    later = history(2)
    result = daily.replay(later, market(), open_rules)
    quiet = daily.signal_sheet(later[later["date"] == DAYS[1]], result, open_rules, rising=False)
    assert quiet.loc[quiet["action"] == "NONE", "reason"].str.startswith("no decision today").all()


def test_psi_is_zero_for_the_same_sample_and_large_for_a_shift():
    rng = np.random.default_rng(1)
    base = rng.normal(size=5000)
    assert checks.psi(base, base) == pytest.approx(0.0, abs=1e-6)
    assert checks.psi(base, base + 2.0) > checks.PSI_WARNING


def test_freshness_allows_a_weekend_but_flags_a_long_gap():
    today = pd.Timestamp("2026-12-07")
    assert checks.freshness(pd.Timestamp("2026-12-04"), today, today)["fresh"]
    assert not checks.freshness(pd.Timestamp("2026-11-27"), today, today)["fresh"]


def test_telegram_message_lists_trades_and_the_disclaimer(capsys, monkeypatch):
    sheet = pd.DataFrame(
        {
            "date": [DAYS[0]] * 3,
            "ticker": ["A.L", "B.L", "C.L"],
            "probability": [0.61, 0.58, 0.55],
            "tail_probability": [0.1] * 3,
            "expected_loss": [0.02] * 3,
            "action": ["BUY", "SELL", "HOLD"],
            "reason": ["top pick", "stop", "inside the hold group"],
        }
    )
    text = telegram.build_message(sheet, {"fresh": True, "drift_warning": False}, "2026-01-05")
    assert "BUY: A.L (61%)" in text and "SELL: B.L (58%) (stop)" in text and "HOLD: C.L" in text
    assert "Not investment advice" in text
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    assert telegram.send(text) is False
    assert "Telegram not configured" in capsys.readouterr().out


def test_message_explains_an_empty_sheet_when_bank_rate_is_rising():
    empty = pd.DataFrame(
        {
            "date": [DAYS[0]],
            "ticker": ["A.L"],
            "probability": [0.5],
            "action": ["NONE"],
            "reason": ["no buy: rate filter"],
        }
    )
    text = telegram.build_message(empty, {"fresh": True, "rate_regime_rising": True}, "2026-12-07")
    assert "Bank Rate is rising" in text


def test_keeping_positions_open_does_not_change_earlier_days():
    rules = engine.Rules(k=3, every=5, hold_rank=3)
    scores = history(12)
    prices = market()["prices"].copy()
    prices.iloc[:, :] += np.arange(len(prices))[:, None] * 0.1
    inputs = {**market(), "prices": prices}
    open_ = daily.replay(scores, inputs, rules)
    start, end = str(scores["date"].min().date()), str(scores["date"].max().date())
    score = scores.pivot(index="date", columns="ticker", values="probability")
    loss = scores.pivot(index="date", columns="ticker", values="expected_loss")
    closed = engine.simulate(prices, score, loss, rules, start, end, inputs["rising"])
    assert open_.equity.iloc[:-1].tolist() == pytest.approx(closed.equity.iloc[:-1].tolist())


def test_a_day_without_scores_changes_nothing():
    rules = engine.Rules(k=2, every=1)
    scores = history(4)
    scores.loc[scores["date"] == DAYS[3], ["probability", "expected_loss"]] = np.nan
    result = daily.replay(scores, market(), rules)
    assert len(result.sells) == 0
    assert set(result.holdings["ticker"]) >= {"A.L", "B.L"}


def test_a_telegram_error_does_not_leak_the_token(monkeypatch):
    class Refused:
        ok, status_code = False, 401

    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "SECRET-TOKEN")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")
    monkeypatch.setattr(telegram.requests, "post", lambda *a, **k: Refused())
    with pytest.raises(RuntimeError) as error:
        telegram.send("hello")
    assert "SECRET-TOKEN" not in str(error.value)


def test_macro_freshness_ignores_publication_dates_after_the_run_date():
    today = pd.Timestamp("2026-12-13 22:00")
    dates = pd.Series(["2026-12-10", "2026-12-11", "2026-12-14", "2026-12-15"])
    latest = checks.latest_published(dates, today)
    assert latest == pd.Timestamp("2026-12-11")
    health = checks.freshness(pd.Timestamp("2026-12-11"), latest, today.normalize())
    assert health["macro_age_days"] == 2
    assert health["latest_macro_date"] == "2026-12-11"
