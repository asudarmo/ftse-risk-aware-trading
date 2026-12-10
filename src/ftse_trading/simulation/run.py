"""Strategies sim1 to sim4, chosen on validation and reported on test.

`uv run python -m ftse_trading.simulation.run` reads data/interim/walkforward.parquet and the saved
prices, picks each strategy's settings on validation by Sharpe ratio, and writes aggregated results
to outputs/ (no daily prices or returns). The best strategy on validation is also run on the test
period for January 2022 members only, and examined by sector, year and rate regime. It stops there:
the choice of the best strategy is gate 6.

- sim1: top 5 by the return model, equal weights, hold until the stock falls out of the top group.
- sim2: as sim1, but only scores at or above a probability threshold chosen on validation.
- sim3: sim1 with a stop at -10%, no stock in the top decile of expected loss, sizes cut by expected
  loss.
- sim4: sim3 that also cuts new positions while Bank Rate is rising.
"""

import argparse
from dataclasses import asdict, replace
from itertools import product
from pathlib import Path

import pandas as pd

from ftse_trading.models import data, evaluate
from ftse_trading.simulation import engine, metrics

PERIODS = {"validation": data.PERIODS["validation"], "test": data.PERIODS["test"]}
MODELS = ["baseline", "random_forest"]
REGIMES = ["fixed", "walkforward"]
HOLD_RANKS = [5, 10, 20, 40]
TARGET_LOSSES = [0.01, 0.02, 0.04]
EXPOSURES = [0.0, 0.5]
BENCHMARK = "FTAL.L"


def load_market(data_dir: Path) -> dict:
    """Prices, sectors, the benchmark and the Bank Rate regime, with no predictions."""
    prices = pd.read_parquet(
        data_dir / "gold_prices_daily.parquet", columns=["ticker", "date", "adj_close", "sector"]
    )
    prices["date"] = pd.to_datetime(prices["date"])
    wide = prices.pivot(index="date", columns="ticker", values="adj_close").sort_index()
    sectors = prices.drop_duplicates("ticker").set_index("ticker")["sector"]
    market = pd.read_parquet(
        data_dir / "gold_market_daily.parquet", columns=["ticker", "date", "adj_close"]
    )
    market = market[market["ticker"] == BENCHMARK]
    index_level = pd.Series(
        market["adj_close"].to_numpy(), index=pd.to_datetime(market["date"])
    ).sort_index()
    macro = pd.read_parquet(
        data_dir / "features_macro.parquet", columns=["published_date", "rate_regime"]
    )
    regime = pd.Series(
        macro["rate_regime"].to_numpy(), index=pd.to_datetime(macro["published_date"])
    ).sort_index()
    rising = (regime.reindex(wide.index, method="ffill") == 1).astype(float)
    return {"prices": wide, "sectors": sectors, "benchmark": index_level, "rising": rising}


def load_inputs(data_dir: Path) -> dict:
    return {
        **load_market(data_dir),
        "predictions": pd.read_parquet(data_dir / "walkforward.parquet"),
    }


def signal_grids(
    predictions: pd.DataFrame, model: str, regime: str, columns: pd.Index
) -> tuple[pd.DataFrame, pd.DataFrame]:
    score = predictions.pivot(index="date", columns="ticker", values=f"{model}_{regime}")
    loss = predictions.pivot(index="date", columns="ticker", values=f"expected_loss_{regime}")
    return score.reindex(columns=columns), loss.reindex(columns=columns)


def settings(
    strategy: str,
    base: engine.Rules,
    hold: int,
    target: float,
    exposure: float,
    threshold: float | None,
) -> engine.Rules:
    rules = replace(base, hold_rank=hold)
    if strategy == "sim2":
        return replace(rules, threshold=threshold)
    if strategy in ("sim3", "sim4"):
        rules = replace(rules, stop=True, avoid_top_decile=True, target_loss=target)
    if strategy == "sim4":
        rules = replace(rules, exposure_rising=exposure)
    return rules


def grid(strategy: str) -> list[tuple[int, float, float]]:
    if strategy in ("sim1", "sim2"):
        return [(h, 0.0, 1.0) for h in HOLD_RANKS]
    if strategy == "sim3":
        return [(h, t, 1.0) for h, t in product(HOLD_RANKS, TARGET_LOSSES)]
    return [(h, t, e) for h, t, e in product(HOLD_RANKS, TARGET_LOSSES, EXPOSURES)]


def run_one(
    inputs: dict,
    model: str,
    regime: str,
    rules: engine.Rules,
    period: str,
    tickers: list[str] | None = None,
) -> engine.Result:
    start, end = PERIODS[period]
    prices = inputs["prices"]
    if tickers is not None:
        prices = prices[[t for t in prices.columns if t in set(tickers)]]
    score, loss = signal_grids(inputs["predictions"], model, regime, prices.columns)
    end = min(pd.Timestamp(end), prices.index.max())
    return engine.simulate(prices, score, loss, rules, start, str(end.date()), inputs["rising"])


def report(result: engine.Result, bench: pd.Series) -> dict:
    out = metrics.measures(result.equity, result.invested)
    out.update(metrics.trade_summary(result.trades, result.traded_value, result.equity))
    other = metrics.measures(bench)
    out["benchmark_cagr"] = other["cagr"]
    out["benchmark_sharpe"] = other["sharpe"]
    out["benchmark_max_drawdown"] = other["max_drawdown"]
    out["cagr_minus_benchmark"] = out["cagr"] - other["cagr"]
    return out


def validation_threshold(predictions: pd.DataFrame, model: str, regime: str) -> float:
    rows = data.check_rows(predictions, *PERIODS["validation"])
    return evaluate.pick_threshold(
        rows["date"], rows[f"{model}_{regime}"].to_numpy(), rows[data.EXCESS].to_numpy(dtype=float)
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/interim"))
    parser.add_argument("--members", type=Path, default=Path("data/raw/members_2022-01-31.csv"))
    args = parser.parse_args()
    inputs = load_inputs(args.data_dir)
    base = engine.Rules()
    selection, results, curves = [], [], {}
    chosen = {}
    for model, regime in product(MODELS, REGIMES):
        threshold = validation_threshold(inputs["predictions"], model, regime)
        for strategy in ["sim1", "sim2", "sim3", "sim4"]:
            best = None
            for hold, target, exposure in grid(strategy):
                rules = settings(strategy, base, hold, target, exposure, threshold)
                result = run_one(inputs, model, regime, rules, "validation")
                bench = metrics.benchmark(inputs["benchmark"], *_span(result))
                row = report(result, bench)
                selection.append(
                    {
                        "model": model,
                        "regime": regime,
                        "strategy": strategy,
                        "hold_rank": hold,
                        "target_loss": target,
                        "exposure_rising": exposure,
                        **row,
                    }
                )
                if best is None or row["sharpe"] > best[0]:
                    best = (row["sharpe"], rules)
            chosen[(model, regime, strategy)] = best[1]
            print(model, regime, strategy, "chosen", flush=True)
    pd.DataFrame(selection).to_csv("outputs/simulation_selection.csv", index=False)

    members = set(pd.read_csv(args.members)["ticker"]) if args.members.exists() else None
    for (model, regime, strategy), rules in chosen.items():
        for period in PERIODS:
            for universe, tickers in [("all", None), ("members_jan_2022", members)]:
                if tickers is None and universe != "all":
                    continue
                if universe != "all" and period != "test":
                    continue
                result = run_one(inputs, model, regime, rules, period, tickers)
                bench = metrics.benchmark(inputs["benchmark"], *_span(result))
                row = report(result, bench)
                results.append(
                    {
                        "model": model,
                        "regime": regime,
                        "strategy": strategy,
                        "period": period,
                        "universe": universe,
                        **{k: v for k, v in asdict(rules).items()},
                        **row,
                    }
                )
                curves[(model, regime, strategy, period, universe)] = (result, bench)
    out = pd.DataFrame(results)
    out.to_csv("outputs/simulation_results.csv", index=False)
    pd.to_pickle(curves, args.data_dir / "simulation_curves.pkl")
    pd.set_option("display.width", 250)
    cols = [
        "model",
        "regime",
        "strategy",
        "period",
        "universe",
        "cagr",
        "sharpe",
        "max_drawdown",
        "turnover",
        "hit_rate",
        "benchmark_cagr",
    ]
    print(out[cols].round(3).to_string())


def _span(result: engine.Result) -> tuple[str, str]:
    return str(result.equity.index[0].date()), str(result.equity.index[-1].date())


if __name__ == "__main__":
    main()
