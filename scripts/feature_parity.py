"""Check that the feature store and the local code give the same training set.

Compares the as-of join with merge_asof, and recomputes the features of a few stocks and the macro
table with pandas, as the local run does.
"""

import argparse
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--src", required=True)
parser.add_argument("--schema", required=True, help="catalog.schema")
args = parser.parse_args()
sys.path.insert(0, args.src)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from databricks.feature_engineering import FeatureEngineeringClient, FeatureLookup  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402
from pyspark.sql import functions as F  # noqa: E402

from ftse_trading.features import build, macro, sets, stock  # noqa: E402

spark = SparkSession.builder.getOrCreate()
schema = args.schema
stock_table = spark.table(f"{schema}.features_stock_daily")

# A random sample, plus rows on days when CPI was published (the same-day case).
releases = (
    spark.table(f"{schema}.gold_macro")
    .where("series = 'cpi_annual' AND published_date >= '2016-01-01'")
    .select(F.col("published_date").alias("date"))
)
keys = stock_table.select("ticker", "date")
sample = (
    keys.orderBy(F.rand(seed=7))
    .limit(3000)
    .unionByName(keys.join(releases, "date", "leftsemi").orderBy(F.rand(seed=8)).limit(1000))
    .distinct()
    .withColumn("market", F.lit("UK"))
)

training = FeatureEngineeringClient().create_training_set(
    df=sample.join(
        spark.table(f"{schema}.targets").select("ticker", "date", "target_beat_ftas_20d"),
        ["ticker", "date"],
    ),
    feature_lookups=[
        FeatureLookup(
            table_name=f"{schema}.features_stock_daily",
            lookup_key="ticker",
            timestamp_lookup_key="date",
        ),
        FeatureLookup(
            table_name=f"{schema}.features_macro_daily",
            lookup_key="market",
            timestamp_lookup_key="date",
        ),
    ],
    label="target_beat_ftas_20d",
)
from_store = sets.add_derived(training.load_df().toPandas())

wanted = sample.select("ticker", "date")
local = build.assemble(
    stock_table.join(wanted, ["ticker", "date"], "leftsemi").toPandas(),
    spark.table(f"{schema}.features_macro_daily").toPandas(),
)

order = ["ticker", "date"]
left = from_store.sort_values(order).reset_index(drop=True)
right = local.sort_values(order).reset_index(drop=True)
assert len(left) == len(right), f"row counts differ: {len(left)} and {len(right)}"
different = [
    c
    for c in sets.FEATURES
    if not np.allclose(
        left[c].to_numpy(dtype=float), right[c].to_numpy(dtype=float), equal_nan=True
    )
]
same_day = int(pd.to_datetime(left["date"]).isin(pd.to_datetime(releases.toPandas()["date"])).sum())
print(f"rows {len(left)}, features {len(sets.FEATURES)}, release-day rows {same_day}")
print(f"columns that differ: {different}")
if different:
    raise RuntimeError(f"Feature store and merge_asof differ in {len(different)} columns")


def differing(computed: pd.DataFrame, stored: pd.DataFrame, keys: list[str], columns: list[str]):
    pair = computed.merge(stored, on=keys, how="outer", suffixes=("_a", "_b"), indicator=True)
    assert (pair["_merge"] == "both").all(), "keys differ between local code and the feature table"
    return [
        c
        for c in columns
        if not np.allclose(
            pair[f"{c}_a"].to_numpy(dtype=float),
            pair[f"{c}_b"].to_numpy(dtype=float),
            rtol=1e-6,
            equal_nan=True,
        )
    ]


tickers = [
    r.ticker for r in keys.select("ticker").distinct().orderBy(F.rand(seed=9)).limit(10).collect()
]
chosen = F.col("ticker").isin(tickers)
gold_prices = spark.table(f"{schema}.gold_prices_daily").where(chosen).toPandas()
market = spark.table(f"{schema}.gold_market_daily").toPandas()
ftas = market.loc[market["ticker"] == "^FTAS", ["date", "close"]]
computed = pd.concat([stock.stock_features(g, ftas) for _, g in gold_prices.groupby("ticker")])
columns = stock.NUMERIC + stock.CANDLE_COLUMNS
# The local run stores numeric features as float32.
computed = computed.astype(dict.fromkeys(stock.NUMERIC, "float32"))
stored = stock_table.where(chosen).select("ticker", "date", *columns).toPandas()
stored = stored.astype(dict.fromkeys(stock.NUMERIC, "float32"))
stock_diff = differing(computed, stored, ["ticker", "date"], columns)

wide = macro.macro_features(spark.table(f"{schema}.gold_macro").toPandas(), market)
stored = spark.table(f"{schema}.features_macro_daily").toPandas()
macro_diff = differing(wide, stored, ["market", "published_date"], macro.NUMERIC + [macro.REGIME])
print(f"stocks recomputed {len(tickers)}, stock columns that differ: {stock_diff}")
print(f"macro columns that differ: {macro_diff}")
if stock_diff or macro_diff:
    raise RuntimeError("Local features and the feature tables differ")
