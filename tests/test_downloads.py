"""Parsers, retries and the unit-jump check. No network access."""

import datetime as dt

import pandas as pd
import pytest

from ftse_trading.data import boe, common, fred, ons, prices, sample


def test_retry_succeeds_after_failures(monkeypatch):
    monkeypatch.setattr(common.time, "sleep", lambda seconds: None)
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise ConnectionError
        return "ok"

    assert common.retry(flaky) == "ok"
    assert len(calls) == 3


def test_retry_raises_last_error(monkeypatch):
    monkeypatch.setattr(common.time, "sleep", lambda seconds: None)
    with pytest.raises(ZeroDivisionError):
        common.retry(lambda: 1 / 0, tries=2)


def test_save_raw_rejects_empty_frame(tmp_path):
    with pytest.raises(ValueError):
        common.save_raw(pd.DataFrame(), "empty", tmp_path)


def test_unit_jumps_flags_pence_pound_glitch_both_ways():
    jumps = prices.find_unit_jumps(pd.Series([250.0, 2.5, 251.0, 252.0]))
    assert list(jumps.index) == [1, 2]


def test_unit_jumps_ignores_large_real_moves_and_gaps():
    assert prices.find_unit_jumps(pd.Series([100.0, 40.0, None, 120.0, 800.0])).empty


def test_parse_fred_drops_missing_values():
    frame = fred.parse_fred_csv("observation_date,DGS10\n2026-01-01,.\n2026-01-02,4.5\n")
    assert frame.to_dict("records") == [{"date": dt.date(2026, 1, 2), "value": 4.5}]


def test_parse_iadb_csv():
    frame = boe.parse_iadb_csv("DATE,IUDBEDR\r\n02 Dec 2026,4\r\n03 Dec 2026,4\r\n")
    assert frame["date"].tolist() == [dt.date(2026, 12, 2), dt.date(2026, 12, 3)]


def test_parse_iadb_rejects_html_error_page():
    with pytest.raises(ValueError):
        boe.parse_iadb_csv("<!DOCTYPE html><html></html>")


def test_parse_spot_rows_picks_maturities_and_skips_blank_days():
    rows = [
        (None, "UK nominal spot curve", None, None),
        ("years:", 0.5, 2, 10),
        (dt.datetime(2026, 1, 1), None, None, None),
        (dt.datetime(2026, 1, 2), 4.0, 4.2, 4.9),
    ]
    frame = boe.parse_spot_rows(rows)
    assert frame.to_dict("records") == [
        {"date": dt.date(2026, 1, 2), "gilt_2y": 4.2, "gilt_10y": 4.9}
    ]


def test_parse_ons_months_and_versions():
    payload = {
        "months": [{"date": "2026 OCT", "value": "3.7"}],
        "versions": [{"label": "v1", "updateDate": "2026-11-18T07:00:00.000Z", "uri": "/x/v1"}],
    }
    assert ons.parse_months(payload).to_dict("records") == [
        {"month": dt.date(2026, 10, 1), "value": 3.7}
    ]
    assert ons.parse_versions(payload)["published_at"][0] == pd.Timestamp("2026-11-18 07:00Z")


def test_one_failing_source_does_not_stop_the_others(tmp_path):
    def broken(out_dir):
        raise ConnectionError("blocked")

    results = sample.run(tmp_path, {"a": broken, "b": lambda out_dir: "fine"})
    assert results["a"]["ok"] is False
    assert results["b"] == {"ok": True, "detail": "fine"}
