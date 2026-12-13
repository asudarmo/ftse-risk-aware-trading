"""Job task: score the latest date, update the paper portfolio, write the signal tables.

Reads the feature tables, loads the live models that a person saved in the Volume
(`ftse_trading.models.final`), and replays the gate 6 strategy over the score history. Writes
the Delta tables `signal_scores` and `signals`. Nothing is traded. The same package code runs in
the run-from-file regime.
"""

import argparse
import sys
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--src", required=True)
parser.add_argument("--schema", required=True, help="catalog.schema")
parser.add_argument("--model", required=True, help="live_models.joblib in the Volume")
parser.add_argument("--results", required=True, help="outputs/simulation_results.csv")
args = parser.parse_args()
sys.path.insert(0, args.src)

import joblib  # noqa: E402
import pandas as pd  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402

from ftse_trading.features import build  # noqa: E402
from ftse_trading.monitoring import checks, telegram  # noqa: E402
from ftse_trading.signals import daily  # noqa: E402

SCORE_SCHEMA = (
    "date timestamp, ticker string, probability double, tail_probability double, "
    "expected_loss double"
)
SIGNAL_SCHEMA = SCORE_SCHEMA + ", action string, reason string"
spark = SparkSession.builder.getOrCreate()
schema = args.schema
bundle = joblib.load(args.model)


def frame(name: str) -> pd.DataFrame:
    out = spark.table(f"{schema}.{name}").toPandas()
    out.attrs = {}
    return out


latest = spark.table(f"{schema}.features_stock_daily").agg({"date": "max"}).collect()[0][0]
stock_rows = spark.table(f"{schema}.features_stock_daily").where(f"date = '{latest}'").toPandas()
macro_rows = frame("features_macro_daily")
rows = build.assemble(stock_rows, macro_rows)
rows["date"] = pd.to_datetime(rows["date"])
probability = bundle["return_model"].predict_proba(rows[bundle["return_columns"]].to_numpy())[:, 1]
today = pd.DataFrame(
    {
        "date": pd.Timestamp(latest),
        "ticker": rows["ticker"].to_numpy(),
        "probability": probability,
        "tail_probability": bundle["tail_model"].frequency(rows),
        "expected_loss": bundle["tail_model"].expected_loss(rows),
    }
)

# The score history, with today's rows replacing any earlier run of the same date.
if spark.catalog.tableExists(f"{schema}.signal_scores"):
    old = frame("signal_scores")
    old["date"] = pd.to_datetime(old["date"])
    history = pd.concat([old[old["date"] != today["date"].iloc[0]], today], ignore_index=True)
else:
    history = today
history = history.sort_values(["date", "ticker"]).reset_index(drop=True)

start = history["date"].min().date()
prices = spark.table(f"{schema}.gold_prices_daily").where(f"date >= '{start}'")
prices = prices.select("ticker", "date", "adj_close").toPandas()
prices["date"] = pd.to_datetime(prices["date"])
wide = prices.pivot(index="date", columns="ticker", values="adj_close").sort_index()
regime = macro_rows.set_index(pd.to_datetime(macro_rows["published_date"]))[
    "rate_regime"
].sort_index()
rising = (regime.reindex(wide.index, method="ffill") == 1).astype(float)
market = {"prices": wide, "rising": rising}

rules = daily.chosen_rules(Path(args.results))
result = daily.replay(history, market, rules)
sheet = daily.signal_sheet(today, result, rules, bool(rising.iloc[-1] == 1))

spark.createDataFrame(history, SCORE_SCHEMA).write.mode("overwrite").option(
    "overwriteSchema", "true"
).saveAsTable(f"{schema}.signal_scores")
if spark.catalog.tableExists(f"{schema}.signals"):
    past = frame("signals")
    past["date"] = pd.to_datetime(past["date"])
    sheet_all = pd.concat([past[past["date"] != today["date"].iloc[0]], sheet], ignore_index=True)
else:
    sheet_all = sheet
spark.createDataFrame(sheet_all, SIGNAL_SCHEMA).write.mode("overwrite").option(
    "overwriteSchema", "true"
).saveAsTable(f"{schema}.signals")

now = pd.Timestamp.today()
health = checks.freshness(
    pd.Timestamp(latest), checks.latest_published(macro_rows["published_date"], now), now
)
health["rate_regime_rising"] = bool(rising.iloc[-1] == 1)
health["model_trained_through"] = bundle["trained_through"]
spark.createDataFrame(
    pd.DataFrame([{"run_date": pd.Timestamp.today().date(), **health}])
).write.mode("append").option("mergeSchema", "true").saveAsTable(f"{schema}.monitoring")
print(f"scored {len(today)} stocks for {latest}, {len(sheet)} signals")
print(telegram.build_message(sheet, health, str(latest)))
