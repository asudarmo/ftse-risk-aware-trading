"""Cleaning rules, lag rules, universe and the daily window. No network access."""

import datetime as dt

import pandas as pd
import pytest

from ftse_trading.data import cleaning, gold, ingest, local, macro, prices, universe


def series(closes, volume=None, dates=None):
    dates = dates or [d.date() for d in pd.bdate_range("2020-01-01", periods=len(closes))]
    frame = pd.DataFrame({"date": dates, "close": closes})
    for column in ["open", "high", "low", "adj_close"]:
        frame[column] = frame["close"]
    frame["volume"] = volume or [1000] * len(closes)
    return frame


def test_temporary_unit_switch_is_repaired():
    out = cleaning.check_prices(series([100.0] * 30 + [1.0] * 10 + [101.0] * 30))
    assert out["close"].between(99, 102).all()
    assert (out["status"] == "repaired").sum() == 10
    assert out.loc[out["status"] == "repaired", "raw_close"].eq(1.0).all()


def test_long_old_history_in_pounds_is_rescaled_to_the_latest_unit():
    out = cleaning.check_prices(series([2.0] * 100 + [202.0] * 30))
    assert out["close"].between(199, 203).all()
    assert (out["status"] == "repaired").sum() == 100


def test_glitch_at_the_end_does_not_rescale_history():
    out = cleaning.check_prices(series([250.0] * 50 + [2.5] * 3))
    assert out["close"].tolist() == [250.0] * 53
    assert (out["status"] == "repaired").sum() == 3


def test_stretch_in_the_wrong_unit_in_the_middle():
    out = cleaning.check_prices(series([200.0] * 30 + [20100.0] * 40 + [300.0] * 30))
    assert out["close"].max() <= 300
    assert (out["status"] == "repaired").sum() == 40


def test_rows_before_a_listing_break_are_dropped():
    out = cleaning.check_prices(series([5.0] * 30 + [200.0] * 30))
    assert (out["reason"] == "before_listing_break").sum() == 30
    assert (out["status"] == "dropped").sum() == 30


def test_100x_move_across_a_long_gap_is_a_listing_break():
    dates = [d.date() for d in pd.bdate_range("2020-01-01", periods=30)]
    dates += [d.date() for d in pd.bdate_range("2021-03-01", periods=30)]
    out = cleaning.check_prices(series([10.0] * 30 + [800.0] * 30, dates=dates))
    assert (out["reason"] == "before_listing_break").sum() == 30


def test_leading_zero_volume_and_bad_prices_are_dropped_for_stocks_only():
    frame = series([10.0, 10.0, 11.0, 0.0, 12.0], volume=[0, 0, 5, 5, 0])
    stock = cleaning.check_prices(frame)
    assert stock["reason"].tolist() == [
        "placeholder_before_first_trade",
        "placeholder_before_first_trade",
        "",
        "no_positive_price",
        "",
    ]
    fx = cleaning.check_prices(frame, is_stock=False)
    assert (fx["status"] == "dropped").sum() == 1


def test_zero_volume_rows_with_a_price_range_are_kept():
    frame = series([10.0, 11.0, 12.0], volume=[0, 0, 5])
    frame["high"] = frame["close"] + 0.5
    assert (cleaning.check_prices(frame)["status"] == "ok").all()


def test_large_real_fall_is_kept():
    out = cleaning.check_prices(series([100.0] * 30 + [30.0] * 30))
    assert (out["status"] == "ok").all()


def test_macro_lags_match_what_a_live_run_sees():
    friday = pd.Series([dt.date(2026, 12, 4)])
    seen = {name: macro.lagged(friday, days).iloc[0] for name, days in macro.LAG_DAYS.items()}
    assert {seen["bank_rate"], seen["gilt_2y"], seen["gilt_10y"]} == {dt.date(2026, 12, 7)}
    assert {seen["sonia"], seen["us_dgs2"], seen["us_dgs10"]} == {dt.date(2026, 12, 8)}


def test_cpi_publication_dates():
    months = pd.DataFrame(
        {
            "month": [dt.date(2015, 12, 1), dt.date(2016, 1, 1), dt.date(2016, 2, 1)],
            "value": [0.2, 0.3, 0.3],
        }
    )
    releases = [
        (dt.date(2016, 1, 19), dt.date(2015, 12, 1)),
        (dt.date(2016, 2, 16), dt.date(2016, 1, 1)),
    ]
    published = macro.cpi_published_dates(months, releases)["published_date"].tolist()
    # Before 2016 and with no known release: the end of the following month.
    assert published == [dt.date(2016, 1, 31), dt.date(2016, 2, 16), dt.date(2016, 3, 31)]


def price_rows(ticker, count, dividend_on=None):
    dates = [d.date() for d in pd.bdate_range("2026-11-02", periods=count)]
    frame = series([100.0] * count, dates=dates).assign(ticker=ticker, stock_splits=0.0)
    frame["dividends"] = [5.0 if i == dividend_on else 0.0 for i in range(count)]
    return frame


def test_daily_fetch_keeps_ten_days_and_refetches_restated_tickers():
    calls = []

    def fake(tickers, start):
        calls.append((tickers, start))
        return pd.concat(
            [price_rows(t, 20, dividend_on=18 if t == "B.L" else None) for t in tickers]
        )

    now = dt.datetime(2026, 12, 6, 20, tzinfo=dt.UTC)
    out = ingest.fetch_prices(["A.L", "B.L"], daily=True, now=now, download=fake)
    assert out.groupby("ticker").size().to_dict() == {"A.L": 10, "B.L": 20}
    assert calls[1] == (["B.L"], ingest.HISTORY_START)


def test_unfinished_trading_day_is_dropped():
    frame = price_rows("A.L", 3)  # 2 to 4 Nov 2026
    at_noon = dt.datetime(2026, 11, 4, 12, tzinfo=dt.UTC)
    assert prices.drop_incomplete(frame, at_noon)["date"].max() == dt.date(2026, 11, 3)


def test_universe_removes_funds_and_maps_sectors():
    constituents = pd.DataFrame(
        {
            "company": ["Man Group", "3i Infrastructure", "A Trust", "A Bank"],
            "ticker": ["EMG.L", "3IN.L", "TRU.L", "BNK.L"],
            "index_name": "FTSE 250",
            "source_label": [
                "Investment Trusts",
                "Financial Services",
                "Investment Trusts",
                "Banks",
            ],
        }
    )
    out = universe.build_universe(constituents, dt.date(2026, 12, 6))
    assert out[["ticker", "sector"]].values.tolist() == [
        ["BNK.L", "Banks"],
        ["EMG.L", "Financial Services"],
    ]
    with pytest.raises(ValueError, match="Unmapped"):
        universe.build_universe(constituents.assign(source_label="Space Mining"), dt.date.today())


def test_yahoo_ticker_form():
    assert [universe.to_yahoo(e) for e in ["BP.", "BT.A", "AV"]] == ["BP.L", "BT-A.L", "AV.L"]


def test_repeated_download_gives_no_duplicate_days(tmp_path):
    first = pd.DataFrame(
        {"ticker": "A.L", "date": ["2026-12-03", "2026-12-04"], "close": [1.0, 2.0]}
    )
    second = pd.DataFrame({"ticker": "A.L", "date": ["2026-12-04"], "close": [3.0]})
    ingest.write(first, tmp_path, "prices_backfill", dt.datetime(2026, 12, 4, 20, tzinfo=dt.UTC))
    ingest.write(second, tmp_path, "prices_daily", dt.datetime(2026, 12, 5, 20, tzinfo=dt.UTC))
    merged = local.merge_landing(tmp_path, ["ticker", "date"])
    assert merged["close"].tolist() == [1.0, 3.0]


def test_release_date_comes_from_the_snapshot_in_london_time():
    payload = {
        "description": {"releaseDate": "2026-10-20T23:00:00.000Z"},
        "months": [{"date": "2026 SEP", "value": "3.6"}],
    }
    assert macro.release_of(payload) == (dt.date(2026, 10, 21), dt.date(2026, 9, 1))


def test_mode_and_window_depend_on_the_last_complete_download(tmp_path):
    now = dt.datetime(2026, 12, 7, 20, tzinfo=dt.UTC)
    frame = pd.DataFrame({"x": [1]})
    ingest.write(frame, tmp_path / "prices", "prices_backfill", now - dt.timedelta(days=40))
    assert ingest.choose_mode(tmp_path) == "backfill"  # macro never arrived
    ingest.write(frame, tmp_path / "macro", "macro_backfill", now - dt.timedelta(days=40))
    assert ingest.choose_mode(tmp_path) == "daily"
    assert ingest.days_to_fetch(tmp_path, now) > 25
    ingest.write(frame, tmp_path / "macro", "macro_daily", now - dt.timedelta(days=1))
    assert ingest.days_to_fetch(tmp_path, now) == ingest.DAILY_DAYS


def test_total_return_includes_the_whole_dividend():
    frame = series([50.0, 47.0]).assign(dividends=[0.0, 2.0])
    out = gold.stock_days(frame)
    assert out["return_1d"].iloc[1] == pytest.approx((47 + 2) / 50 - 1)
    assert out["price_return_1d"].iloc[1] == pytest.approx(47 / 50 - 1)
    assert out["adj_close"].iloc[1] == 47.0
    assert out["adj_close"].iloc[1] / out["adj_close"].iloc[0] - 1 == pytest.approx(
        out["return_1d"].iloc[1]
    )


def test_implausible_dividend_is_removed_and_real_special_is_kept():
    wrong = series([30.0, 29.0]).assign(dividends=[0.0, 12.0])
    real = series([900.0, 400.0]).assign(dividends=[0.0, 500.0])
    assert cleaning.check_prices(wrong)["dividends"].tolist() == [0.0, 0.0]
    assert cleaning.check_prices(wrong)["reason"].iloc[1] == "implausible_dividend"
    assert cleaning.check_prices(real)["dividends"].tolist() == [0.0, 500.0]


def test_bad_high_and_low_are_repaired():
    frame = series([600.0, 1400.0, 500.0])
    frame.loc[0, "low"] = 5.9  # pounds instead of pence
    frame.loc[1, "low"] = 0.1  # nonsense
    frame.loc[2, "high"] = 50000.0
    out = cleaning.check_prices(frame)
    assert out["low"].tolist() == pytest.approx([590.0, 1400.0, 500.0])
    assert out["high"].iloc[2] == pytest.approx(500.0)
    assert (out["status"] == "repaired").all()


def test_long_stale_run_is_dropped_and_short_one_kept():
    volume = [5, 0, 0, 0, 0, 0, 0, 5, 0, 0, 5]
    out = cleaning.check_prices(series([10.0] * 11, volume=volume))
    assert out["reason"].tolist().count("stale_price_run") == 6
    assert (out["status"].iloc[8:] == "ok").all()


@pytest.mark.parametrize("tick", [300.0, 0.33])
def test_single_bad_tick_does_not_remove_history(tick):
    out = cleaning.check_prices(series([10.0] * 30 + [tick] + [10.0] * 30))
    assert (out["status"] != "dropped").all()


def test_us_markets_are_public_one_weekday_later():
    frame = series([1.0, 2.0], dates=[dt.date(2026, 12, 4), dt.date(2026, 12, 7)])
    lagged = gold.market_days(frame, lagged=True)["published_date"].tolist()
    assert lagged == [dt.date(2026, 12, 7), dt.date(2026, 12, 8)]
    same = gold.market_days(frame, lagged=False)["published_date"].tolist()
    assert same == [dt.date(2026, 12, 4), dt.date(2026, 12, 7)]


def test_unfinished_us_bar_and_weekend_rows_are_dropped():
    frame = pd.DataFrame(
        {
            "ticker": ["^VIX", "^VIX", "A.L", "GBPUSD=X"],
            "date": [dt.date(2026, 12, 3), dt.date(2026, 12, 4), dt.date(2026, 12, 4)]
            + [dt.date(2026, 11, 29)],
        }
    )
    kept = prices.drop_incomplete(frame, dt.datetime(2026, 12, 4, 18, tzinfo=dt.UTC))
    assert kept.values.tolist() == [
        ["^VIX", dt.date(2026, 12, 3)],
        ["A.L", dt.date(2026, 12, 4)],
    ]


def test_foreign_prices_use_the_last_rate_before_the_day():
    frame = series([30.0, 31.0, 33.0]).assign(dividends=[0.0, 0.5, 0.0])
    fx = pd.DataFrame({"date": frame["date"], "close": [1.25, 1.20, 1.50]})
    out = gold.to_sterling(frame, fx, "USD")
    # The first day has no earlier rate. Later days use the previous day's rate.
    assert out["close"].tolist() == pytest.approx([31 / 1.25 * 100, 33 / 1.20 * 100])
    assert out["dividends"].iloc[0] == pytest.approx(0.5 / 1.25 * 100)
    assert gold.to_sterling(frame, None, "GBp")["close"].tolist() == [30.0, 31.0, 33.0]


def test_unsupported_or_changing_currency_is_dropped():
    members = pd.DataFrame({"ticker": ["A.L", "B.L", "C.L"]})
    lookup = {"A.L": ("USD", False), "B.L": ("CHF", False), "C.L": ("EUR", True)}
    out = universe.add_currency(members, lookup.get)
    assert out.values.tolist() == [["A.L", "USD"]]


def test_changed_quote_currency_is_reported():
    members = pd.DataFrame({"ticker": ["A.L", "B.L"], "currency": ["GBp", "USD"]})
    assert universe.changed_currencies(members, {"A.L": "USD", "B.L": "USD"}.get) == {"A.L": "USD"}


def test_old_member_tables_are_parsed_with_epic_or_ticker_columns():
    from ftse_trading.data import members

    rows = "".join(f"<tr><td>Firm {i}</td><td>AB{i}.</td></tr>" for i in range(5))
    html = f"<table><tr><th>Company</th><th>EPIC</th></tr>{rows}</table>"
    out = members.parse_members(html, "FTSE 100", size=5)
    assert out["ticker"].tolist() == [f"AB{i}.L" for i in range(5)]
    html = html.replace("EPIC", "Ticker[3]")
    assert len(members.parse_members(html, "FTSE 250", size=5)) == 5
