"""Export gold tables to parquet files in the Volume.

These files contain prices, so they are for private use and are not published (see the decision on
Yahoo's terms). The publishable snapshot of features and forward returns follows in M3.
"""

import argparse
from pathlib import Path

from pyspark.sql import SparkSession

TABLES = ["gold_prices_daily", "gold_market_daily", "gold_macro"]

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--schema", required=True, help="catalog.schema")
parser.add_argument("--out-dir", type=Path, required=True)
args = parser.parse_args()
spark = SparkSession.builder.getOrCreate()
args.out_dir.mkdir(parents=True, exist_ok=True)

for name in TABLES:
    frame = spark.table(f"{args.schema}.{name}").toPandas()
    frame.attrs = {}  # Spark Connect adds query metrics that parquet cannot store
    frame.to_parquet(args.out_dir / f"{name}.parquet", index=False)
    print(f"{name}: {len(frame)} rows")
