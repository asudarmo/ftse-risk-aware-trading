"""Job task: Unity Catalog feature tables and the separate targets table from the gold tables.

Features are computed by the package functions over the whole history. Later runs merge every row
and delete rows that are no longer in gold, so repairs and dropped prices reach the feature tables.
"""

import argparse
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--src", required=True)
parser.add_argument("--schema", required=True, help="catalog.schema")
args = parser.parse_args()
sys.path.insert(0, args.src)

import pandas as pd  # noqa: E402
from databricks.feature_engineering import FeatureEngineeringClient  # noqa: E402
from pyspark import cloudpickle  # noqa: E402
from pyspark.sql import SparkSession  # noqa: E402

from ftse_trading.features import cross, macro, stock, targets  # noqa: E402

# Python workers cannot see the workspace folder, so these modules travel with the functions.
for module in [cross, stock, targets]:
    cloudpickle.register_pickle_by_value(module)

spark = SparkSession.builder.getOrCreate()
client = FeatureEngineeringClient()
schema = args.schema

prices = spark.table(f"{schema}.gold_prices_daily").select(
    "ticker", "date", "open", "high", "low", "close", "adj_close", "dividends", "volume", "sector"
)
market = spark.table(f"{schema}.gold_market_daily")
ftas = market.where("ticker = '^FTAS'").select("date", "close").toPandas()

columns = stock.NUMERIC + stock.CANDLE_COLUMNS
stock_schema = "ticker string, date date, " + ", ".join(f"{c} double" for c in columns)


def features(group: pd.DataFrame) -> pd.DataFrame:
    return stock.stock_features(group, ftas)


per_stock = prices.groupBy("ticker").applyInPandas(features, schema=stock_schema)
per_stock = per_stock.join(prices.select("ticker", "sector").distinct(), "ticker")

cross_columns = list(cross.NUMERIC)
cross_schema = "ticker string, date date, " + ", ".join(f"{c} double" for c in cross_columns)


def compare(day: pd.DataFrame) -> pd.DataFrame:
    return pd.concat([day[["ticker", "date"]], cross.cross_features_all(day)], axis=1)


inputs = ["ticker", "date", "sector", "growth_20d", "growth_60d", "growth_250d", "vol_60d"]
compared = per_stock.select(inputs).groupBy("date").applyInPandas(compare, schema=cross_schema)
per_stock = per_stock.join(compared, ["ticker", "date"])

wide = macro.macro_features(spark.table(f"{schema}.gold_macro").toPandas(), market.toPandas())


def write(name: str, frame, keys: list[str], time_column: str) -> None:
    table = f"{schema}.{name}"
    if not spark.catalog.tableExists(table):
        client.create_table(
            name=table,
            primary_keys=keys,
            timeseries_columns=time_column,
            df=frame,
            description="Point-in-time features. See _docs/data-dictionary.md",
        )
    else:
        client.write_table(name=table, df=frame, mode="merge")
        frame.select(keys).createOrReplaceTempView("current_keys")
        match = " AND ".join(f"c.{key} = t.{key}" for key in keys)
        spark.sql(
            f"DELETE FROM {table} t WHERE NOT EXISTS (SELECT 1 FROM current_keys c WHERE {match})"
        )
    print(f"{name}: {spark.table(table).count()} rows")


write("features_stock_daily", per_stock, ["ticker", "date"], "date")
write(
    "features_macro_daily",
    spark.createDataFrame(wide),
    ["market", "published_date"],
    "published_date",
)

target_columns = [c for c in targets.TO_PREDICT] + [c for c in targets.OTHER_COLUMNS]
target_schema = "ticker string, date date, " + ", ".join(
    f"{c} {'date' if c == 'label_end_date' else 'double'}" for c in target_columns
)


def labels(group: pd.DataFrame) -> pd.DataFrame:
    return targets.targets(group, ftas)[["ticker", "date", *target_columns]]


(
    prices.groupBy("ticker")
    .applyInPandas(labels, schema=target_schema)
    .write.mode("overwrite")
    .option("overwriteSchema", "true")
    .saveAsTable(f"{schema}.targets")
)
print(f"targets: {spark.table(f'{schema}.targets').count()} rows")
