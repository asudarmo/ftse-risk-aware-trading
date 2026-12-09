"""Rank and macro-change feature variants. Synthetic data only."""

import numpy as np
import pandas as pd
import pytest

from ftse_trading.features import variants


def macro_table(rows: int = 900) -> pd.DataFrame:
    rng = np.random.default_rng(2)
    frame = pd.DataFrame({c: rng.normal(size=rows).cumsum() for c in variants.MACRO_LEVELS})
    frame["published_date"] = pd.bdate_range("2015-01-01", periods=rows).date
    return frame


def test_macro_changes_only_use_earlier_rows():
    full = variants.macro_changes(macro_table())
    early = variants.macro_changes(macro_table().iloc[:500])
    cols = variants.MACRO_NEW
    pd.testing.assert_frame_equal(full[cols].iloc[:500], early[cols], check_exact=False)


def test_macro_change_and_range_position_definitions():
    table = macro_table()
    out = variants.macro_changes(table)
    i = 400
    level = table["bank_rate"]
    assert out["bank_rate_chg_3m"][i] == pytest.approx(level[i] - level[i - variants.THREE_MONTHS])
    window = level[max(0, i - variants.THREE_YEARS + 1) : i + 1]
    expected = (level[i] - window.min()) / (window.max() - window.min())
    assert out["bank_rate_pos_3y"][i] == pytest.approx(expected)
    assert out["bank_rate_pos_3y"].dropna().between(0, 1).all()


def test_ranks_are_percentiles_within_each_date():
    frame = pd.DataFrame(
        {
            "date": ["a", "a", "a", "b", "b"],
            "growth_5d": [1.0, 3.0, 2.0, 9.0, np.nan],
        }
    )
    out = variants.add_ranks(frame, ["growth_5d"])
    assert out["rk_growth_5d"].iloc[:3].tolist() == pytest.approx([1 / 3, 1.0, 2 / 3])
    assert out["rk_growth_5d"].iloc[3] == 1.0
    assert np.isnan(out["rk_growth_5d"].iloc[4])


def test_variant_sets_swap_columns_and_keep_the_rest():
    raw, ranked = variants.feature_set("raw"), variants.feature_set("ranked")
    changes = variants.feature_set("ranked_macro_changes")
    assert set(variants.RANK_COLUMNS) <= set(ranked) and not set(variants.RANKED) & set(ranked)
    assert set(variants.MACRO_NEW) <= set(changes) and "bank_rate" not in changes
    assert "bank_rate" in ranked and len(raw) > 0
