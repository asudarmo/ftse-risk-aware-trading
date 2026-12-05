"""Test a time series feature table and an as-of join, including a same-day publication.

The result is compared with pandas merge_asof, which the local mode will use.
"""

import argparse
import datetime as dt
import json

import pandas as pd
from databricks.feature_engineering import FeatureEngineeringClient, FeatureLookup
from pyspark.sql import SparkSession

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--schema", required=True, help="catalog.schema")
schema = parser.parse_args().schema

spark = SparkSession.builder.getOrCreate()
client = FeatureEngineeringClient()
table = f"{schema}.feasibility_macro"
spark.sql(f"DROP TABLE IF EXISTS {table}")


def day(d: int) -> dt.date:
    return dt.date(2026, 1, d)


macro = pd.DataFrame(
    {"market": ["UK", "UK"], "published_date": [day(7), day(14)], "cpih": [3.1, 3.4]}
)
client.create_table(
    name=table,
    primary_keys=["market", "published_date"],
    timeseries_columns="published_date",
    df=spark.createDataFrame(macro),
    description="M1 feasibility test, safe to drop",
)

# Before any value, on the first publication day, between releases, on the second, and after it.
labels = pd.DataFrame(
    {"market": "UK", "date": [day(6), day(7), day(13), day(14), day(20)], "label": [0, 1, 0, 1, 0]}
)
training = client.create_training_set(
    df=spark.createDataFrame(labels),
    feature_lookups=[
        FeatureLookup(table_name=table, lookup_key="market", timestamp_lookup_key="date")
    ],
    label="label",
    exclude_columns=["market"],
)
# market is excluded and date is kept, so rows are compared in date order.
joined = training.load_df().toPandas().sort_values("date")["cpih"]

expected = pd.merge_asof(
    labels.assign(date=pd.to_datetime(labels["date"])),
    macro.assign(published_date=pd.to_datetime(macro["published_date"])),
    left_on="date",
    right_on="published_date",
    by="market",
)["cpih"]


def clean(values: pd.Series) -> list:
    return [None if pd.isna(v) else float(v) for v in values]


result = {"feature_store": clean(joined), "merge_asof": clean(expected)}
result["parity"] = result["feature_store"] == result["merge_asof"]
spark.sql(f"DROP TABLE IF EXISTS {table}")
print("RESULTS " + json.dumps(result))
if not result["parity"]:
    raise SystemExit("As-of join does not match merge_asof")
