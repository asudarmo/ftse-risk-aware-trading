"""A quick vectorised simulation of sim1, with approximate returns on capital.

Every 20th trading date the strategy buys the 5 stocks with the highest score and holds them for 20
trading days, as the label does. A cycle earns the average forward total return of its picks minus
the round trip cost, and capital compounds from cycle to cycle. There are no stops, no hold rank and
no daily path, so it is an approximation of the exact simulation in `engine.py`, which stays the
reference. `uv run python -m ftse_trading.simulation.vector` writes aggregated results only.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from ftse_trading.models import data, evaluate

K = 5
EVERY = 20
CYCLES_PER_YEAR = 252 / EVERY
SCORES = ["baseline", "random_forest"]
REGIMES = ["fixed", "walkforward"]


def cycle_returns(frame: pd.DataFrame, score: str, k: int = K, every: int = EVERY) -> pd.Series:
    """Net return of each cycle: the mean forward return of the top k, less the round trip cost.

    `frame` has date, ticker, a score column and `fwd_total_return_20d`. Rows with no score or no
    realised return are ignored."""
    rows = frame.dropna(subset=[score, "fwd_total_return_20d"])
    dates = np.sort(rows["date"].unique())[::every]
    picked = rows[rows["date"].isin(dates)]
    top = picked.sort_values(["date", score], ascending=[True, False]).groupby("date").head(k)
    return top.groupby("date")["fwd_total_return_20d"].mean() - evaluate.COST


def measures(returns: pd.Series) -> dict:
    """CAGR, Sharpe ratio (no risk-free rate), maximum drawdown and hit rate of the cycles."""
    if returns.empty:
        return {"cycles": 0, "cagr": np.nan, "sharpe": np.nan, "max_drawdown": np.nan}
    equity = (1 + returns).cumprod()
    years = len(returns) / CYCLES_PER_YEAR
    growth = float(equity.iloc[-1])
    std = float(returns.std())
    return {
        "cycles": len(returns),
        "cagr": growth ** (1 / years) - 1 if growth > 0 else np.nan,
        "sharpe": float(returns.mean() / std * np.sqrt(CYCLES_PER_YEAR)) if std else 0.0,
        "max_drawdown": float((equity / equity.cummax().clip(lower=1) - 1).min()),
        "cycle_hit_rate": float((returns > 0).mean()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/interim"))
    args = parser.parse_args()
    predictions = pd.read_parquet(args.data_dir / "walkforward.parquet")
    realised = pd.read_parquet(
        args.data_dir / "targets.parquet", columns=["ticker", "date", "fwd_total_return_20d"]
    )
    realised["date"] = pd.to_datetime(realised["date"])
    frame = predictions.merge(realised, on=["ticker", "date"], how="inner")
    rows = []
    for period in ["validation", "test"]:
        start, end = data.PERIODS[period]
        in_period = frame[frame["date"].between(start, end)]
        for model in SCORES:
            for regime in REGIMES:
                result = measures(cycle_returns(in_period, f"{model}_{regime}"))
                rows.append({"period": period, "model": model, "fit": regime, **result})
    out = pd.DataFrame(rows)
    out.to_csv("outputs/vectorised_sim1.csv", index=False)
    print(out.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
