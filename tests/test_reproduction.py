"""The pinned reproduction: committed universe, fixed end date and download fingerprints."""

import datetime as dt

import pandas as pd
import pytest

from ftse_trading.data import fingerprint, ingest


def _make(root, name):
    folder = root / name
    folder.mkdir()
    return folder


def _landing(tmp_path, close=10.0, dividend=0.5):
    (tmp_path / "prices").mkdir()
    (tmp_path / "macro").mkdir()
    prices = pd.DataFrame(
        {
            "ticker": "AAA.L",
            "date": ["2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07"],
            "open": 1.0,
            "high": 2.0,
            "low": 0.5,
            "close": [close, 11.0, 12.0, 13.0],
            "volume": 100.0,
            "dividends": [0.0, dividend, 0.0, 0.0],
            "stock_splits": 0.0,
            "downloaded_at": "2026-12-11T10:00:00Z",
        }
    )
    prices.to_csv(tmp_path / "prices" / "prices_backfill_x.csv", index=False)
    macro = pd.DataFrame(
        {
            "series": "bank_rate",
            "date": ["2026-12-03", "2026-12-04"],
            "value": [4.0, 4.0],
            "published_date": ["2026-12-04", "2026-12-07"],
            "downloaded_at": "2026-12-11T10:00:00Z",
        }
    )
    macro.to_csv(tmp_path / "macro" / "macro_backfill_x.csv", index=False)
    return tmp_path


def test_cut_keeps_prices_up_to_the_end_and_macro_published_by_then(tmp_path):
    prices = pd.DataFrame({"date": ["2026-12-04", "2026-12-07"], "ticker": "A"})
    macro = pd.DataFrame({"published_date": ["2026-12-04", "2026-12-07"], "series": "x"})
    p, m = ingest.cut_at(prices, macro, dt.date(2026, 12, 4))
    assert list(p["date"]) == ["2026-12-04"]
    assert list(m["published_date"]) == ["2026-12-04"]


def test_fixed_end_date_needs_a_full_download(tmp_path):
    with pytest.raises(ValueError):
        ingest.run(tmp_path, mode="daily", end_date=dt.date(2026, 12, 4))


def test_committed_universe_is_the_default_and_has_the_expected_columns():
    members = ingest.pinned_universe()
    assert len(members) == 257
    assert members["ticker"].is_unique
    assert {"ticker", "sector", "currency", "index_name"} <= set(members.columns)


def test_fingerprint_ignores_rows_after_the_end_and_matches_itself(tmp_path):
    landing = _landing(tmp_path)
    mine = fingerprint.fingerprint(landing, dt.date(2026, 12, 4))
    price = mine[mine["kind"] == "price"].iloc[0]
    assert price["rows"] == 3 and price["last_date"] == "2026-12-04"
    assert mine[mine["kind"] == "macro"].iloc[0]["rows"] == 1
    assert fingerprint.compare(mine, mine).empty


def test_fingerprint_reports_which_kind_of_field_differs(tmp_path):
    a = fingerprint.fingerprint(_landing(_make(tmp_path, "a")), dt.date(2026, 12, 4))
    b = fingerprint.fingerprint(_landing(_make(tmp_path, "b"), dividend=0.6), dt.date(2026, 12, 4))
    c = fingerprint.fingerprint(_landing(_make(tmp_path, "c"), close=10.5), dt.date(2026, 12, 4))
    assert fingerprint.compare(b, a)["difference"].tolist() == ["dividends differ"]
    assert fingerprint.compare(c, a)["difference"].tolist() == ["prices or values differ"]
