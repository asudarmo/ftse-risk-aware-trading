"""Daily signals and the paper portfolio.

Each run scores the latest date, appends the scores to a history, and replays the gate 6 strategy
over that history with the exact simulation. The orders the replay leaves open at the last close
are the day's signals. Nothing is traded. The paper portfolio is the replay itself, so it follows
the same rules and costs as the backtest.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from ftse_trading.models import data
from ftse_trading.simulation import engine, run

SCORES = "signal_scores.parquet"
SHEET_COLUMNS = [
    "date",
    "ticker",
    "probability",
    "tail_probability",
    "expected_loss",
    "action",
    "reason",
]


def latest_date(data_dir: Path) -> pd.Timestamp:
    dates = pd.read_parquet(data_dir / "features_stock.parquet", columns=["date"])["date"]
    return pd.Timestamp(dates.max())


def chosen_rules(results: Path = Path("outputs/simulation_results.csv")) -> engine.Rules:
    """The gate 6 strategy: random forest, walk-forward, sim4, with its validation settings."""
    table = pd.read_csv(results)
    row = table[
        (table["model"] == "random_forest")
        & (table["regime"] == "walkforward")
        & (table["strategy"] == "sim4")
        & (table["period"] == "validation")
        & (table["universe"] == "all")
    ].iloc[0]
    return engine.Rules(
        k=int(row["k"]),
        hold_rank=int(row["hold_rank"]),
        every=int(row["every"]),
        stop=True,
        avoid_top_decile=True,
        target_loss=float(row["target_loss"]),
        exposure_rising=float(row["exposure_rising"]),
    )


def score_latest(data_dir: Path, bundle: dict) -> pd.DataFrame:
    """Probability of beating the index and expected tail loss of every stock on the latest date."""
    day = latest_date(data_dir)
    frame = data.load(data_dir, f"{day.year}-01-01", str(day.date()))
    rows = frame[frame["date"] == day]
    tail_model = bundle["tail_model"]
    probability = bundle["return_model"].predict_proba(rows[bundle["return_columns"]].to_numpy())[
        :, 1
    ]
    return pd.DataFrame(
        {
            "date": day,
            "ticker": rows["ticker"].to_numpy(),
            "probability": probability,
            "tail_probability": tail_model.frequency(rows),
            "expected_loss": tail_model.expected_loss(rows),
        }
    )


def append_scores(data_dir: Path, today: pd.DataFrame) -> pd.DataFrame:
    """The score history with today's rows replacing any earlier run of the same date."""
    path = data_dir / SCORES
    history = pd.read_parquet(path) if path.exists() else today.iloc[:0]
    history = history[history["date"] != today["date"].iloc[0]]
    out = pd.concat([history, today], ignore_index=True).sort_values(["date", "ticker"])
    out.to_parquet(path, index=False)
    return out


def replay(history: pd.DataFrame, market: dict, rules: engine.Rules) -> engine.Result:
    """The paper portfolio from the first scored date to the last, with orders left open."""
    prices = market["prices"]
    score = history.pivot(index="date", columns="ticker", values="probability")
    loss = history.pivot(index="date", columns="ticker", values="expected_loss")
    start, end = str(history["date"].min().date()), str(history["date"].max().date())
    return engine.simulate(
        prices,
        score.reindex(columns=prices.columns),
        loss.reindex(columns=prices.columns),
        rules,
        start,
        end,
        market["rising"],
        liquidate=False,
    )


def signal_sheet(
    today: pd.DataFrame, result: engine.Result, rules: engine.Rules, rising: bool
) -> pd.DataFrame:
    """One row per stock, with the models' numbers, an action and the reason for it.

    Actions are BUY, SELL, HOLD or NONE. Probability is the chance of beating the index over 20
    days. Tail probability is the chance of a fall of 10% or more. Expected loss is their product
    with the expected size, as in the tail-risk model.
    """
    days = len(result.equity)
    decision_day = (days - 1) % rules.every == 0
    wait = rules.every - (days - 1) % rules.every
    sheet = today.copy()
    rank = sheet["probability"].rank(ascending=False, method="first")
    cut = float(np.nanquantile(sheet["expected_loss"], 0.9))
    sells = dict(zip(result.sells["ticker"], result.sells["reason"], strict=True))
    buys, held = set(result.buys["ticker"]), set(result.holdings["ticker"])

    def decide(i) -> tuple[str, str]:
        name = sheet["ticker"][i]
        if name in buys:
            return "BUY", f"rank {int(rank[i])}, bought at the next close"
        if name in sells:
            return "SELL", sells[name]
        if name in held:
            return "HOLD", f"rank {int(rank[i])}, inside the hold group"
        if rising and rules.exposure_rising <= 0:
            return "NONE", "no buy: rate filter"
        if not decision_day:
            return "NONE", f"no decision today, next in {wait} trading days"
        if sheet["expected_loss"][i] >= cut:
            return "NONE", "no buy: riskiest tenth by expected loss"
        if rank[i] > rules.k:
            return "NONE", f"no buy: outside the top {rules.k}"
        return "NONE", "no buy: no free slot"

    decided = [decide(i) for i in sheet.index]
    sheet["action"] = [d[0] for d in decided]
    sheet["reason"] = [d[1] for d in decided]
    order = {"BUY": 0, "SELL": 1, "HOLD": 2, "NONE": 3}
    sheet["_order"] = sheet["action"].map(order)
    return sheet.sort_values(["_order", "probability"], ascending=[True, False])[SHEET_COLUMNS]


def run_day(data_dir: Path, bundle: dict, results: Path = Path("outputs/simulation_results.csv")):
    """Score the latest date, update the paper portfolio and return today's signal sheet."""
    today = score_latest(data_dir, bundle)
    history = append_scores(data_dir, today)
    market = run.load_market(data_dir)
    rules = chosen_rules(results)
    result = replay(history, market, rules)
    rising = bool(market["rising"].iloc[-1] == 1)
    return today, signal_sheet(today, result, rules, rising), result


def publish(sheet: pd.DataFrame, path: Path = Path("outputs/signal_history.csv")) -> None:
    """Append the day's sheet to the public history: tickers, model outputs, action and reason."""
    old = pd.read_csv(path, parse_dates=["date"]) if path.exists() else sheet.iloc[:0]
    old = old[old["date"] != sheet["date"].iloc[0]] if len(sheet) else old
    pd.concat([old, sheet], ignore_index=True).to_csv(path, index=False)
