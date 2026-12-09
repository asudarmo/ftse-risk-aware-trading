"""Features, targets and the as-of join. Synthetic data only."""

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ftse_trading.features import build, cross, dictionary, macro, sets, stock, targets

DATES = [d.date() for d in pd.bdate_range("2020-01-01", periods=600)]
CUT = 450


def walk(seed: int, start: float = 100.0) -> np.ndarray:
    steps = np.random.default_rng(seed).normal(0, 0.015, len(DATES))
    return start * np.exp(np.cumsum(steps))


def prices(seed: int = 1, ticker: str = "A.L") -> pd.DataFrame:
    close = walk(seed)
    rng = np.random.default_rng(seed + 100)
    return pd.DataFrame(
        {
            "ticker": ticker,
            "date": DATES,
            "open": close * (1 + rng.normal(0, 0.003, len(DATES))),
            "high": close * 1.01,
            "low": close * 0.99,
            "close": close,
            "adj_close": close * np.linspace(0.8, 1.0, len(DATES)),
            "volume": rng.integers(1_000, 10_000, len(DATES)).astype(float),
            "dividends": np.where(np.arange(len(DATES)) % 120 == 60, close * 0.02, 0.0),
            "sector": "Banks",
        }
    )


def ftas() -> pd.DataFrame:
    return pd.DataFrame({"date": DATES, "close": walk(7, 4000.0)})


def test_stock_features_do_not_change_when_later_data_is_removed():
    full = stock.stock_features(prices(), ftas())
    early = prices().iloc[:CUT].copy()
    early["adj_close"] *= 1.1  # a later dividend rescales the whole adjusted series
    part = stock.stock_features(early, ftas().iloc[:CUT])
    pd.testing.assert_frame_equal(full.iloc[:CUT], part, check_exact=False, rtol=1e-6, atol=1e-8)
    assert full[stock.NUMERIC].iloc[-1].notna().all()


def test_stock_features_ignore_the_adjustment_anchor_when_prices_tie():
    ticks = prices()
    for column in ["open", "high", "low", "close"]:
        ticks[column] = ticks[column].round()  # whole pence, so many highs and lows tie
    early = ticks.iloc[:CUT].copy()
    early["adj_close"] *= 0.9731
    full = stock.stock_features(ticks, ftas())
    part = stock.stock_features(early, ftas().iloc[:CUT])
    pd.testing.assert_frame_equal(full.iloc[:CUT], part, check_exact=False, rtol=1e-9)

    split = ticks.copy()
    for column in ["open", "high", "low", "close", "dividends"]:
        split[column] /= 3  # a later share split restates the whole history
    restated = stock.stock_features(split, ftas())
    pd.testing.assert_frame_equal(full, restated, check_exact=False, rtol=1e-6, atol=1e-8)


def test_windows_restart_after_a_gap():
    gappy = prices()
    gappy = pd.concat([gappy.iloc[:300], gappy.iloc[330:]])
    out = stock.stock_features(gappy, ftas())
    after = out.iloc[300]
    assert np.isnan(after["growth_1d"]) and np.isnan(after["growth_20d"])


def macro_inputs() -> tuple[pd.DataFrame, pd.DataFrame]:
    rows = []
    for i, series in enumerate(macro.MACRO_SERIES):
        step = 20 if series == "cpi_annual" else 1
        for n, day in enumerate(DATES[::step]):
            published = (pd.Timestamp(day) + pd.offsets.BDay(1)).date()
            value = i + n * 0.01
            rows.append(
                {"series": series, "date": day, "value": value, "published_date": published}
            )
    market = []
    for i, ticker in enumerate(macro.MARKETS):
        for day, close in zip(DATES, walk(i + 20)):
            market.append({"ticker": ticker, "date": day, "close": close, "published_date": day})
    return pd.DataFrame(rows), pd.DataFrame(market)


def test_macro_features_do_not_change_when_later_publications_are_removed():
    rows, market = macro_inputs()
    cut = DATES[CUT]
    full = macro.macro_features(rows, market)
    part = macro.macro_features(
        rows[rows["published_date"] <= cut], market[market["published_date"] <= cut]
    )
    pd.testing.assert_frame_equal(full.iloc[: len(part)], part)


def test_as_of_join_uses_same_day_publication_but_nothing_later():
    stock_rows = pd.DataFrame(
        {"ticker": "A.L", "date": [dt.date(2026, 1, d) for d in [6, 7, 13, 14, 20]]}
    ).assign(sector="Banks")
    published = pd.DataFrame(
        {
            "market": "UK",
            "published_date": [dt.date(2026, 1, 7), dt.date(2026, 1, 14)],
            "bank_rate": [3.1, 3.4],
            "bank_rate_chg_60": [0.0, 0.5],
            "gilt_2y_chg_20": [0.1, 0.2],
            macro.REGIME: [0.0, 1.0],
        }
    )
    out = build.assemble(stock_rows, published)
    assert out["bank_rate"].fillna(-1).tolist() == [-1, 3.1, 3.1, 3.4, 3.4]
    assert out["regime_rising"].tolist() == [0, 0, 0, 1, 1]
    assert out["rate_chg_x_banks"].iloc[3] == 0.5 and out["rate_chg_x_media"].iloc[3] == 0


def test_targets_use_trading_dates_and_stay_empty_while_pending():
    frame, index = prices(), ftas()
    out = targets.targets(frame, index)
    i = 100
    expected = frame["close"][i + 20] / frame["close"][i] - 1
    market = index["close"][i + 20] / index["close"][i] - 1
    assert out["fwd_price_return_20d"][i] == pytest.approx(expected)
    assert out["fwd_excess_return_20d"][i] == pytest.approx(expected - market)
    assert out["target_beat_ftas_20d"][i] == float(expected > market)
    assert out["label_end_date"][i] == DATES[i + 20]
    assert out["fwd_total_return_20d"][i] != out["fwd_price_return_20d"][i]
    assert out["target_beat_ftas_20d"].tail(20).isna().all()
    assert out["target_beat_ftas_20d"].iloc[-21:-20].notna().all()


def test_worst_close_uses_the_dividend_adjusted_series_over_the_next_twenty_closes():
    frame = prices()
    out = targets.targets(frame, ftas())
    i = 100
    window = frame["adj_close"].iloc[i + 1 : i + 21]
    assert out["fwd_min_total_return_20d"][i] == pytest.approx(
        window.min() / frame["adj_close"][i] - 1
    )
    assert out["fwd_min_total_return_20d"].tail(20).isna().all()
    assert (out["fwd_min_total_return_20d"].dropna() <= out["fwd_total_return_20d"].dropna()).all()


def test_no_label_for_a_price_on_a_day_without_an_index_level():
    index = ftas().drop(index=100)
    out = targets.targets(prices(), index)
    assert np.isnan(out["target_beat_ftas_20d"].iloc[100])
    assert not np.isnan(out["target_beat_ftas_20d"].iloc[101])


def test_targets_are_empty_when_the_stock_is_missing_at_the_end_date():
    frame = prices()
    gappy = pd.concat([frame.iloc[:200], frame.iloc[260:]]).reset_index(drop=True)
    out = targets.targets(gappy, ftas())
    assert np.isnan(out["fwd_price_return_20d"][190])  # end date falls inside the gap
    assert out["label_end_date"][170] == DATES[190]


def test_cross_features_compare_within_the_date():
    rows = pd.DataFrame(
        {
            "date": [1, 1, 1, 2],
            "sector": ["Banks", "Banks", "Media", "Banks"],
            "growth_20d": [0.1, 0.3, -0.2, 0.5],
            "growth_60d": [0.0, 0.0, 0.0, 0.0],
            "growth_250d": [0.0, 0.1, 0.2, 0.3],
            "vol_60d": [0.01, 0.02, 0.03, 0.04],
        }
    )
    out = cross.cross_features_all(rows)
    assert out["rel_sector_20d"].tolist() == pytest.approx([-0.1, 0.1, 0.0, 0.0])
    assert out["rank_growth_20d"].tolist() == pytest.approx([2 / 3, 1.0, 1 / 3, 1.0])


def test_feature_sets_and_targets_do_not_overlap():
    assert len(sets.FEATURES) == len(set(sets.FEATURES))
    assert not set(sets.FEATURES) & set(sets.TO_PREDICT)
    assert not set(sets.FEATURES) & set(targets.OTHER_COLUMNS)
    assert len(sets.NEW_FEATURES) >= 20 and set(sets.NEW_FEATURES) <= set(sets.FEATURES)


def test_full_build_produces_every_declared_feature():
    rows, market = macro_inputs()
    two = pd.concat([prices(1, "A.L"), prices(2, "B.L")], ignore_index=True)
    index = market[market["ticker"] == "^FTAS"]
    tables = build.build_features(two, market, rows)
    training = build.assemble(tables["features_stock"], tables["features_macro"], tables["targets"])
    assert set(sets.FEATURES + sets.TO_PREDICT) <= set(training.columns)
    assert len(training) == len(two) and len(index) == len(DATES)


def test_data_dictionary_is_complete_and_up_to_date():
    documented = [name for group in sets.descriptions().values() for name in group]
    assert set(sets.FEATURES + sets.TO_PREDICT) <= set(documented)
    path = Path(__file__).resolve().parents[1] / "_docs" / "data-dictionary.md"
    assert path.read_text(encoding="utf-8") == dictionary.render(), (
        "Run: uv run python -m ftse_trading.features.dictionary"
    )
