"""Job task: record row counts for each layer and check the data layer after a pipeline run."""

import argparse
import datetime as dt

from pyspark.sql import SparkSession

LAYERS = [
    "bronze_prices",
    "bronze_macro",
    "bronze_universe",
    "silver_prices_merged",
    "silver_prices",
    "quarantine_prices",
    "silver_macro",
    "gold_prices_daily",
    "gold_market_daily",
    "gold_macro",
]
MIN_GOLD_ROWS = 1_000_000

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--schema", required=True, help="catalog.schema")
schema = parser.parse_args().schema
spark = SparkSession.builder.getOrCreate()

run_at = dt.datetime.now(dt.UTC)
counts = {name: spark.table(f"{schema}.{name}").count() for name in LAYERS}
spark.createDataFrame(
    [(run_at, name, rows) for name, rows in counts.items()],
    "run_at timestamp, table_name string, rows long",
).write.mode("append").saveAsTable(f"{schema}.ops_row_counts")
for name, rows in counts.items():
    print(f"{name}: {rows}")

duplicates = spark.sql(
    f"SELECT count(*) FROM (SELECT ticker, date FROM {schema}.gold_prices_daily "
    "GROUP BY ticker, date HAVING count(*) > 1)"
).first()[0]
print(f"duplicate stock-days in gold: {duplicates}")
for row in spark.table(f"{schema}.quarantine_counts").collect():
    print(
        f"quarantine {row['status']} {row['reason']}: {row['rows']} rows, {row['tickers']} tickers"
    )
latest = spark.sql(f"SELECT max(date) FROM {schema}.gold_prices_daily").first()[0]
print(f"latest price date: {latest}")

if duplicates or counts["gold_prices_daily"] < MIN_GOLD_ROWS:
    raise RuntimeError(f"Data checks failed: {duplicates} duplicates, {counts}")
