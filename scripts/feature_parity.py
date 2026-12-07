"""Check that the feature store's as-of join and the local merge_asof give the same training set."""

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

from ftse_trading.features import build, sets  # noqa: E402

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
