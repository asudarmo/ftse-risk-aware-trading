"""Metrics, block resampling and the probability threshold rule.

Neighbouring days share most of their 20-day label, so uncertainty comes from resampling whole
blocks of 20 trading days.
"""

import numpy as np
import pandas as pd
from sklearn.metrics import log_loss, roc_auc_score

from ftse_trading.models.data import EXCESS, TARGET

BLOCK_DAYS = 20
COST = 0.007  # round trip: 0.5% stamp duty plus 0.1% a side for spread and commission
PICK_SHARES = [0.01, 0.02, 0.05, 0.10, 0.20, 0.30]
MIN_DATE_SHARE = 0.2  # a threshold must pick something on at least this share of days
RESAMPLES = 2000
SEED = 7


def daily_auc(dates: pd.Series, y: np.ndarray, p: np.ndarray) -> pd.Series:
    """AUC within each date: the chance a winner is ranked above a loser of the same day."""
    frame = pd.DataFrame({"date": np.asarray(dates), "y": y, "p": p})
    frame["rank"] = frame.groupby("date")["p"].rank()
    grouped = frame.groupby("date")
    positives = grouped["y"].sum()
    negatives = grouped.size() - positives
    rank_sum = (frame["rank"] * frame["y"]).groupby(frame["date"]).sum()
    auc = (rank_sum - positives * (positives + 1) / 2) / (positives * negatives)
    return auc[(positives > 0) & (negatives > 0)]


def _block_ids(dates: pd.Index) -> np.ndarray:
    return pd.Series(dates).rank(method="dense").sub(1).floordiv(BLOCK_DAYS).to_numpy(int)


def block_interval(daily: pd.DataFrame, statistic, resamples: int = RESAMPLES) -> tuple:
    """95% interval of `statistic(sums)` over resampled blocks.

    `daily` holds one row per date with additive columns. `statistic` takes a table of column sums.
    """
    blocks = daily.groupby(_block_ids(daily.index)).sum()
    draw = np.random.default_rng(SEED).integers(0, len(blocks), (resamples, len(blocks)))
    sums = {c: blocks[c].to_numpy()[draw].sum(axis=1) for c in blocks}
    with np.errstate(invalid="ignore", divide="ignore"):
        values = statistic(sums)
    return tuple(np.nanquantile(values, [0.025, 0.975]))


def mean_auc_interval(auc: pd.Series, other: pd.Series | None = None) -> tuple:
    """Interval of the mean daily AUC, or of its difference from `other` on the same dates."""
    values = auc if other is None else auc - other.reindex(auc.index)
    daily = pd.DataFrame({"total": values, "days": 1.0})
    return block_interval(daily, lambda s: s["total"] / s["days"])


def pick_threshold(dates: pd.Series, p: np.ndarray, excess: np.ndarray) -> float:
    """The probability threshold whose picks gain most in total after costs.

    Each pick earns its excess return minus the round-trip cost, so widening the picks only helps
    while the added rows more than pay their cost. Candidates keep the top 1% to 30% of rows.
    Returns infinity (pick nothing) if no candidate gains. Call this with validation rows only.
    """
    dates = pd.Series(np.asarray(dates))
    best, threshold = 0.0, float("inf")
    for share in PICK_SHARES:
        candidate = float(np.quantile(p, 1 - share))
        picked = p >= candidate
        if picked.mean() > PICK_SHARES[-1] + 0.01:  # tied probabilities pick far too many
            continue
        if dates[picked].nunique() < MIN_DATE_SHARE * dates.nunique():
            continue
        value = float(np.sum(excess[picked] - COST))
        if value > best:
            best, threshold = value, candidate
    return threshold


def summarise(rows: pd.DataFrame, p: np.ndarray, threshold: float) -> dict:
    """Metrics of one model on one period. `rows` are labelled rows."""
    y = rows[TARGET].to_numpy(dtype=int)
    excess = rows[EXCESS].to_numpy(dtype=float)
    picked = p >= threshold
    auc = daily_auc(rows["date"], y, p)
    daily = (
        pd.DataFrame(
            {
                "date": rows["date"].to_numpy(),
                "rows": 1,
                "wins": y,
                "picks": picked.astype(int),
                "pick_wins": y * picked,
            }
        )
        .groupby("date")
        .sum()
    )
    low, high = mean_auc_interval(auc)
    lift_low = lift_high = np.nan
    if picked.any():
        lift_low, lift_high = block_interval(
            daily, lambda s: s["pick_wins"] / s["picks"] - s["wins"] / s["rows"]
        )
    precision = float(y[picked].mean()) if picked.any() else np.nan
    return {
        "rows": len(rows),
        "base_rate": float(y.mean()),
        "daily_auc": float(auc.mean()),
        "daily_auc_low": low,
        "daily_auc_high": high,
        "pooled_auc": float(roc_auc_score(y, p)),
        "log_loss": float(log_loss(y, p, labels=[0, 1])),
        "share_picked": float(picked.mean()),
        "precision": precision,
        "precision_lift": precision - float(y.mean()),
        "precision_lift_low": lift_low,
        "precision_lift_high": lift_high,
        "picks_beating_by_cost": float((excess[picked] > COST).mean()) if picked.any() else np.nan,
        "all_beating_by_cost": float((excess > COST).mean()),
        # Return values: kept on this machine only, never published.
        "private_mean_net_excess": float(excess[picked].mean() - COST) if picked.any() else np.nan,
    }
