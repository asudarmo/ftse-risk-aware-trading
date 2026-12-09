"""Tail-risk labels, frequency and severity, recalibration and sizing. Synthetic data only."""

import numpy as np
import pandas as pd
import pytest

from ftse_trading.models import data
from ftse_trading.risk import sizing, tail

COLUMNS = ["a", "b"]


def table(rows: int = 6000, seed: int = 3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    a, b = rng.normal(size=rows), rng.normal(size=rows)
    risk = 1 / (1 + np.exp(-(-1.8 + 0.9 * a)))
    event = rng.random(rows) < risk
    loss = np.where(
        event, 0.10 + rng.gamma(2.0, 0.02 * np.exp(0.3 * b)), rng.uniform(0, 0.09, rows)
    )
    return pd.DataFrame({"a": a, "b": b, data.WORST: -loss})


def test_labels_cap_the_loss_and_measure_the_excess_beyond_ten_percent():
    frame = pd.DataFrame({data.WORST: [-0.05, -0.10, -0.25, -1.4, np.nan]})
    rows = tail.labelled(frame)
    assert rows["event"].tolist() == [0, 1, 1, 1]
    assert rows["loss"].tolist() == pytest.approx([0.0, 0.10, 0.25, 1.0])
    assert rows["excess"].iloc[2] == pytest.approx(0.15)
    assert rows["excess"].iloc[3] == pytest.approx(0.90)
    assert rows["excess"].iloc[0] != rows["excess"].iloc[0]  # no excess without an event
    assert rows["excess"].iloc[1] > 0  # a loss of exactly 10% still has a positive excess


def test_model_recovers_frequency_and_orders_expected_loss():
    frame = table()
    model = tail.TailModel(COLUMNS, C=1.0, alpha=1.0).fit(frame)
    p = model.frequency(frame)
    events = tail.labelled(frame)["event"].to_numpy()
    assert p.mean() == pytest.approx(events.mean(), abs=0.02)
    assert np.corrcoef(p, frame["a"])[0, 1] > 0.9
    expected = model.expected_loss(frame)
    assert np.allclose(expected, p * (tail.THRESHOLD + model.excess(frame)))
    assert (expected > 0).all()


def test_intercept_shift_matches_the_target_share_and_keeps_order():
    p = np.random.default_rng(1).uniform(0.02, 0.4, 5000)
    shift = tail.shift_intercept(p, 0.30)
    moved = tail.apply_shift(p, shift)
    assert moved.mean() == pytest.approx(0.30, abs=1e-4)
    assert (np.argsort(moved) == np.argsort(p)).all()


def test_weights_fall_with_expected_loss_and_avoid_the_top():
    expected = np.array([0.005, 0.02, 0.04, 0.08])
    w = sizing.weights(expected, target_loss=0.02, cap=1.0, avoid_above=0.06)
    assert w.tolist() == pytest.approx([1.0, 1.0, 0.5, 0.0])


def test_recalibration_uses_the_previous_year_and_only_known_labels():
    from ftse_trading.risk import report

    dates = pd.to_datetime(["2020-06-01"] * 50 + ["2021-06-01"] * 50)
    rows = pd.DataFrame(
        {
            "date": dates,
            "label_end_date": dates + pd.Timedelta(days=30),
            data.WORST: np.r_[np.full(40, -0.02), np.full(10, -0.2), np.full(100 - 50, -0.02)],
        }
    )
    p = np.full(100, 0.5)
    out = report.recalibrated(rows, p, "2020-01-01", "2021-12-31")
    assert (out[:50] == 0.5).all()  # no earlier year, so unchanged
    assert out[50:].mean() == pytest.approx(0.2, abs=1e-3)  # 10 of 50 events in 2020


def test_summary_and_calibration_ratios_are_one_for_a_perfect_model():
    from ftse_trading.risk import report

    rng = np.random.default_rng(5)
    n = 4000
    p = rng.uniform(0.05, 0.4, n)
    event = (rng.random(n) < p).astype(int)
    rows = pd.DataFrame(
        {
            "date": pd.to_datetime("2020-01-01") + pd.to_timedelta(np.arange(n) // 20, unit="D"),
            "event": event,
            "loss": event * 0.15,
            "excess": np.where(event == 1, 0.05, np.nan),
            **{c: 0.0 for c in report.SECTOR_COLUMNS},
        }
    )
    rows["sector_banks"] = 1.0
    expected = p * 0.15
    out = report.summarise(rows, p, expected, base=float(event.mean()))
    assert out["ae_frequency"] == pytest.approx(1.0, abs=0.05)
    assert out["ae_loss"] == pytest.approx(1.0, abs=0.08)
    table = report.calibration(rows, p, expected)
    assert set(table["by"]) == {"decile", "year", "sector"}
    assert len(table[table["by"] == "decile"]) == 10
