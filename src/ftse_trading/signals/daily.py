"""Daily signals and the paper portfolio.

Each run scores the latest date, appends the scores to a history, and replays the gate 6 strategy
over that history with the exact simulation. The orders the replay leaves open at the last close
are the day's signals. Nothing is traded. The paper portfolio is the replay itself, so it follows
the same rules and costs as the backtest.
"""

from pathlib import Path

import pandas as pd

from ftse_trading.models import data
from ftse_trading.simulation import engine, run

SCORES = "signal_scores.parquet"
SHEET_COLUMNS = ["date", "ticker", "probability", "expected_loss", "action"]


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


def signal_sheet(today: pd.DataFrame, result: engine.Result) -> pd.DataFrame:
    """One row per stock that is bought, sold or held, with the model's numbers."""
    action = {t: "HOLD" for t in result.holdings["ticker"]}
    action.update(
        {
            t: f"SELL ({r})"
            for t, r in zip(result.sells["ticker"], result.sells["reason"], strict=True)
        }
    )
    action.update({t: "BUY" for t in result.buys["ticker"]})
    sheet = today[today["ticker"].isin(action)].copy()
    sheet["action"] = sheet["ticker"].map(action)
    order = {"BUY": 0, "SELL": 1, "HOLD": 2}
    sheet["_order"] = sheet["action"].str.split(" ").str[0].map(order)
    return sheet.sort_values(["_order", "probability"], ascending=[True, False])[SHEET_COLUMNS]


def run_day(data_dir: Path, bundle: dict, results: Path = Path("outputs/simulation_results.csv")):
    """Score the latest date, update the paper portfolio and return today's signal sheet."""
    today = score_latest(data_dir, bundle)
    history = append_scores(data_dir, today)
    result = replay(history, run.load_market(data_dir), chosen_rules(results))
    return today, signal_sheet(today, result), result


def publish(sheet: pd.DataFrame, path: Path = Path("outputs/signal_history.csv")) -> None:
    """Append the day's signals to the public history (date, ticker, probability, action)."""
    old = pd.read_csv(path, parse_dates=["date"]) if path.exists() else sheet.iloc[:0]
    old = old[old["date"] != sheet["date"].iloc[0]] if len(sheet) else old
    pd.concat([old, sheet], ignore_index=True).to_csv(path, index=False)
