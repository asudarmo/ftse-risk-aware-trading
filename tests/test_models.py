"""Folds, purge, metrics and the threshold rule. Synthetic data only."""

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score

from ftse_trading.features import sets
from ftse_trading.models import data, estimators, evaluate, train

DATES = pd.bdate_range("2011-01-03", "2013-12-31")


def table(stocks: int = 12, seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = np.repeat(DATES, stocks)
    ends = pd.Series(DATES).shift(-20)
    signal = rng.normal(size=len(dates))
    excess = 0.02 * signal + rng.normal(0, 0.05, len(dates))
    frame = pd.DataFrame(
        {
            "ticker": np.tile([f"S{i}" for i in range(stocks)], len(DATES)),
            "date": dates,
            "label_end_date": np.repeat(ends.to_numpy(), stocks),
            "rel_sector_20d": signal,
        }
    )
    known = frame["label_end_date"].notna()
    frame[data.EXCESS] = np.where(known, excess, np.nan)
    frame[data.TARGET] = np.where(known, (excess > 0).astype(float), np.nan)
    return frame


def test_fitting_rows_only_use_labels_known_before_the_cutoff():
    rows = data.training_rows(table(), "2013-01-01", every=1)
    assert rows["label_end_date"].max() < pd.Timestamp("2013-01-01")
    # The last fitting date is 20 trading days before the end of 2012.
    gap = DATES[(DATES > rows["date"].max()) & (DATES < "2013-01-01")]
    assert len(gap) == 20


def test_every_fifth_date_keeps_all_stocks_of_those_dates():
    rows = data.training_rows(table(), "2013-01-01")
    full = data.training_rows(table(), "2013-01-01", every=1)
    assert rows["date"].nunique() == int(np.ceil(full["date"].nunique() / data.EVERY))
    assert (rows.groupby("date").size() == 12).all()


def test_folds_expand_and_never_overlap_the_checked_year():
    pairs = list(data.folds(table(), [2012, 2013]))
    assert len(pairs[0][0]) < len(pairs[1][0])
    for fitting, checking in pairs:
        assert fitting["label_end_date"].max() < checking["date"].min()
        assert checking["date"].dt.year.nunique() == 1


def test_periods_leave_gaps_and_match_gate_2():
    assert data.PERIODS["train"] == ("2005-01-01", "2016-12-31")
    assert data.PERIODS["validation"] == ("2017-02-01", "2021-12-31")
    assert data.PERIODS["test"][0] == "2022-02-01"


def test_models_never_see_labels_or_keys():
    banned = {"ticker", "date", "label_end_date", data.TARGET, data.EXCESS}
    for spec in estimators.MODELS.values():
        assert not banned & set(spec.columns)
        assert set(spec.columns) <= set(sets.FEATURES)
    assert not any(c.startswith(("bank_rate", "gilt", "regime", "cpi")) for c in data.NO_MACRO)


def test_daily_auc_matches_sklearn():
    rows = data.check_rows(table(), "2012-01-01", "2012-01-31")
    p = np.random.default_rng(3).random(len(rows))
    auc = evaluate.daily_auc(rows["date"], rows[data.TARGET].to_numpy(), p)
    day = rows["date"] == auc.index[0]
    assert auc.iloc[0] == pytest.approx(roc_auc_score(rows.loc[day, data.TARGET], p[day]))
    flat = evaluate.daily_auc(rows["date"], rows[data.TARGET].to_numpy(), np.full(len(rows), 0.5))
    assert (flat == 0.5).all()


def ranked_rows():
    dates = pd.Series(np.repeat(DATES[:100], 100))
    return dates, np.tile(np.linspace(0.01, 1, 100), 100)


def test_threshold_widens_only_while_picks_pay_their_cost():
    dates, p = ranked_rows()
    excess = np.where(p > 0.9, 0.03, 0.004)  # below the top tenth a pick does not cover costs
    assert (p >= evaluate.pick_threshold(dates, p, excess)).mean() == pytest.approx(0.10)


def test_threshold_picks_nothing_when_no_pick_covers_costs():
    dates, p = ranked_rows()
    assert evaluate.pick_threshold(dates, p, np.full(len(p), 0.005)) == float("inf")
    flat = np.full(len(p), 0.5)  # all tied: any threshold would pick everything
    assert evaluate.pick_threshold(dates, flat, np.full(len(p), 0.05)) == float("inf")


def test_threshold_comes_from_validation_and_is_applied_to_test(monkeypatch):
    periods = {"validation": ("2012-01-01", "2012-12-31"), "test": ("2013-02-01", "2100-01-01")}
    monkeypatch.setattr(data, "PERIODS", periods)
    frame = table(stocks=40)
    p = frame["rel_sector_20d"].rank(pct=True)
    first = train.score(frame, p)
    changed = frame.copy()
    changed.loc[changed["date"] >= "2013-01-01", data.EXCESS] *= -1
    again = train.score(changed, p)
    assert np.isfinite(first[0]["threshold"])
    assert first[0]["threshold"] == first[1]["threshold"] == again[1]["threshold"]


def test_interval_is_repeatable_and_covers_the_mean():
    auc = pd.Series(np.random.default_rng(4).normal(0.52, 0.05, 400), index=DATES[:400])
    low, high = evaluate.mean_auc_interval(auc)
    assert low < auc.mean() < high
    assert (low, high) == evaluate.mean_auc_interval(auc)


def test_clipping_limits_come_from_the_fitting_rows_only():
    clip = estimators.Clip().fit(np.arange(101.0).reshape(-1, 1))
    assert clip.transform(np.array([[1000.0], [-1000.0]])).ravel().tolist() == [99.0, 1.0]


@pytest.mark.parametrize("name", ["one_signal", "xgboost"])
def test_same_seed_gives_the_same_predictions(name):
    frame = table(stocks=80)
    spec = estimators.Spec(estimators.MODELS[name].make, ["rel_sector_20d"], [{}])
    params = {"max_depth": 2, "n_estimators": 20} if name == "xgboost" else {}
    fitting = data.training_rows(frame, "2013-01-01")
    first = train.predict(train.fit(spec, params, fitting), spec, frame)
    again = train.predict(train.fit(spec, params, fitting), spec, frame)
    assert np.array_equal(first, again)
    labelled = data.check_rows(frame, "2013-01-01", "2013-12-31")
    metrics = evaluate.summarise(labelled, first[labelled.index], np.quantile(first, 0.9))
    assert metrics["daily_auc"] > 0.55 and 0 < metrics["share_picked"] < 0.3
