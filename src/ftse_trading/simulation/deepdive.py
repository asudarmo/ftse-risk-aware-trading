"""Strategy comparison, the best strategy's growth chart and its deep dive.

`uv run python -m ftse_trading.simulation.deepdive` reads outputs/simulation_results.csv and the
private curves saved by `simulation.run`. It writes aggregated tables and growth charts to
outputs/. Trades are summarised by sector, year of entry and Bank Rate regime at entry. The best
strategy is the one with the highest validation Sharpe ratio. Which strategy to use is gate 6.
"""

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from ftse_trading.simulation import metrics

KEY = ["model", "regime", "strategy"]
BLUE, ORANGE, INK, MUTED, GRID = "#2a78d6", "#eb6834", "#0b0b0b", "#52514e", "#e4e3df"


def comparison(results: pd.DataFrame) -> pd.DataFrame:
    """One row per strategy with validation and test measures side by side."""
    full = results[results["universe"] == "all"]
    wide = full.pivot_table(index=KEY, columns="period", values=["cagr", "sharpe", "max_drawdown"])
    wide.columns = [f"{period}_{measure}" for measure, period in wide.columns]
    extras = full[full["period"] == "test"].set_index(KEY)[
        ["turnover", "hit_rate", "share_invested"]
    ]
    out = wide.join(extras.add_prefix("test_")).reset_index()
    members = results[(results["universe"] != "all")].set_index(KEY)[["cagr", "sharpe"]]
    out = out.join(members.add_prefix("test_members_jan_2022_"), on=KEY)
    out = out.sort_values("validation_sharpe", ascending=False).reset_index(drop=True)
    out.insert(0, "validation_rank", out.index + 1)
    out["chosen"] = out["validation_rank"] == 1
    return out


def exposure_matched(bench: pd.Series, share: float) -> pd.Series:
    """The benchmark held `share` of the time on average, with the rest in cash, from 1."""
    returns = bench.pct_change().fillna(0.0)
    return (1 + share * returns).cumprod()


def trades_with_sector(trades: pd.DataFrame, sectors: pd.Series) -> pd.DataFrame:
    out = trades.copy()
    out["sector"] = out["ticker"].map(sectors)
    out["year"] = pd.to_datetime(out["entry_date"]).dt.year
    out["regime"] = out["rising_at_entry"].map({1.0: "rising", 0.0: "not rising"})
    return out


def summarise(trades: pd.DataFrame, by: str) -> pd.DataFrame:
    grouped = trades.groupby(by)["net_return"]
    return pd.DataFrame(
        {
            "trades": grouped.size(),
            "hit_rate": grouped.apply(lambda s: (s > 0).mean()),
            "mean_net_return_per_trade": grouped.mean(),
        }
    ).reset_index()


def matched_table(curves: dict, key: tuple) -> pd.DataFrame:
    """The chosen strategy, the benchmark and an exposure-matched benchmark, by period."""
    rows = []
    for period in ["validation", "test"]:
        result, bench = curves[(*key, period, "all")]
        share = float(result.invested.mean())
        lines = {
            "chosen strategy": result.equity,
            "benchmark FTAL.L": bench,
            "benchmark at the same average exposure": exposure_matched(bench, share),
        }
        for name, curve in lines.items():
            rows.append(
                {
                    "period": period,
                    "line": name,
                    "share_invested": share if "same" in name or name == "chosen strategy" else 1.0,
                    **metrics.measures(curve),
                }
            )
    return pd.DataFrame(rows)


def growth_chart(curves: dict, key: tuple, path: str) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    for ax, period in zip(axes, ["validation", "test"], strict=True):
        result, bench = curves[(*key, period, "all")]
        ax.plot(
            result.equity.index, result.equity / result.equity.iloc[0], color=BLUE, label="Strategy"
        )
        ax.plot(bench.index, bench, color=ORANGE, label="FTAL.L total return")
        share = float(result.invested.mean())
        ax.plot(
            bench.index,
            exposure_matched(bench, share),
            color=MUTED,
            linestyle="--",
            label=f"FTAL.L at the strategy's {share:.0%} average exposure",
        )
        ax.set_title(f"Growth of 1, {period}", loc="left", fontsize=11)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.grid(axis="y", color=GRID)
    axes[0].legend(frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/interim"))
    args = parser.parse_args()
    results = pd.read_csv("outputs/simulation_results.csv")
    table = comparison(results)
    table.to_csv("outputs/strategy_comparison.csv", index=False)
    best = tuple(table.loc[0, KEY])
    print("best on validation:", best)
    curves = pd.read_pickle(args.data_dir / "simulation_curves.pkl")
    prices = pd.read_parquet(
        args.data_dir / "gold_prices_daily.parquet", columns=["ticker", "sector"]
    )
    sectors = prices.drop_duplicates("ticker").set_index("ticker")["sector"]
    parts = {"sector": [], "year": [], "regime": []}
    # The best strategy may skip trades while Bank Rate rises, so it has no rising-regime trades.
    # The same model without the regime filter (sim3) is added to show both regimes.
    keys = [best] + ([(best[0], best[1], "sim3")] if best[2] == "sim4" else [])
    for key in keys:
        for period in ["validation", "test"]:
            trades = trades_with_sector(curves[(*key, period, "all")][0].trades, sectors)
            for by, frames in parts.items():
                frame = summarise(trades, by)
                frame.insert(0, "strategy", key[2])
                frame.insert(0, "period", period)
                frames.append(frame)
    for by, frames in parts.items():
        pd.concat(frames).to_csv(f"outputs/deep_dive_{by}.csv", index=False)
    matched_table(curves, best).to_csv("outputs/exposure_matched_benchmark.csv", index=False)
    growth_chart(curves, best, "outputs/growth_best_strategy.png")
    pd.set_option("display.width", 250)
    print(table.round(3).to_string())


if __name__ == "__main__":
    main()
