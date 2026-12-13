"""Monitoring: freshness, recent out-of-sample quality and feature drift.

Everything returned is an aggregate. The recent quality figures use the walk-forward predictions
of the last 12 months with known labels, because live signals take 20 trading days to resolve.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from ftse_trading.models import data, evaluate
from ftse_trading.risk import tail

DRIFT_FEATURES = ["vol_20d", "growth_20d", "rsi", "rel_sector_20d", "volume_ratio_20d"]
PSI_WARNING = 0.25
STALE_DAYS = 4  # calendar days, so a weekend alone is not stale
TOP_PICKS = 5


def psi(reference: np.ndarray, recent: np.ndarray, bins: int = 10) -> float:
    """Population stability index of `recent` against `reference`, on the reference deciles."""
    reference, recent = reference[~np.isnan(reference)], recent[~np.isnan(recent)]
    edges = np.unique(np.quantile(reference, np.linspace(0, 1, bins + 1)))
    if len(edges) < 3 or len(recent) == 0:
        return float("nan")
    edges[0], edges[-1] = -np.inf, np.inf
    a = np.histogram(reference, edges)[0] / len(reference)
    b = np.histogram(recent, edges)[0] / len(recent)
    a, b = np.clip(a, 1e-4, None), np.clip(b, 1e-4, None)
    return float(((b - a) * np.log(b / a)).sum())


def latest_published(dates: pd.Series, today: pd.Timestamp) -> pd.Timestamp:
    """The latest publication date on or before `today`. Release dates are worked out in advance,
    so the table also holds dates that are still to come, and those are not news yet."""
    published = pd.to_datetime(dates)
    return published[published <= today.normalize()].max()


def freshness(latest_price: pd.Timestamp, latest_macro: pd.Timestamp, today: pd.Timestamp) -> dict:
    price_age = int((today - latest_price).days)
    macro_age = int((today - latest_macro).days)
    return {
        "latest_price_date": latest_price.date().isoformat(),
        "price_age_days": price_age,
        "latest_macro_date": latest_macro.date().isoformat(),
        "macro_age_days": macro_age,
        "fresh": price_age <= STALE_DAYS,
    }


def recent_quality(walkforward: pd.DataFrame, months: int = 12) -> dict:
    """Hit rate of the top picks, daily AUC and tail calibration over the last labelled months."""
    labelled = walkforward[walkforward[data.TARGET].notna()]
    end = labelled["date"].max()
    rows = labelled[labelled["date"] > end - pd.DateOffset(months=months)]
    auc = evaluate.daily_auc(
        rows["date"], rows[data.TARGET].to_numpy(), rows["random_forest_walkforward"].to_numpy()
    )
    top = rows.assign(
        rank=rows.groupby("date")["random_forest_walkforward"].rank(ascending=False, method="first")
    )
    top = top[top["rank"] <= TOP_PICKS]
    events = tail.labelled(rows)
    return {
        "quality_window_end": end.date().isoformat(),
        "daily_auc": float(auc.mean()),
        "top5_hit_rate": float(top[data.TARGET].mean()),
        "base_rate": float(rows[data.TARGET].mean()),
        "tail_ae_frequency": float(
            events["event"].mean() / events["probability_walkforward"].mean()
        ),
    }


def drift(data_dir: Path, today_features: pd.DataFrame, training: pd.DataFrame) -> dict:
    """PSI of a few key features, the latest day against the training sample."""
    out = {}
    for column in DRIFT_FEATURES:
        out[f"psi_{column}"] = psi(
            training[column].to_numpy(dtype=float), today_features[column].to_numpy(dtype=float)
        )
    out["drift_warning"] = bool(np.nanmax(list(out.values())) > PSI_WARNING)
    return out
