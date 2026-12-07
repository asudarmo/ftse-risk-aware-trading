"""Lakeflow declarative pipeline: landing CSV files to bronze, silver and gold tables.

Run in triggered mode. Bronze reads only new files and silver keeps the newest copy of each key.
The cleaning and gold rules are the functions in the package, which the local mode also uses.
"""

import sys

import pandas as pd
from pyspark import cloudpickle
from pyspark import pipelines as dp
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

spark = SparkSession.getActiveSession()
sys.path.insert(0, spark.conf.get("ftse.src"))

from ftse_trading.data import cleaning, gold  # noqa: E402
from ftse_trading.data.gold import FX_TICKERS, INDEX_TICKERS, US_TICKERS  # noqa: E402

# Python workers cannot see the workspace folder, so these modules travel with the functions.
cloudpickle.register_pickle_by_value(cleaning)
cloudpickle.register_pickle_by_value(gold)

LANDING = spark.conf.get("ftse.landing")
INTERNAL_COLUMNS = ["downloaded_at", "raw_close", "raw_dividends", "status", "reason"]

PRICE_SCHEMA = (
    "ticker string, date date, open double, high double, low double, close double, "
    "adj_close double, volume double, dividends double, stock_splits double, "
    "downloaded_at timestamp"
)
MACRO_SCHEMA = (
    "series string, date date, value double, published_date date, downloaded_at timestamp"
)
UNIVERSE_SCHEMA = (
    "company string, ticker string, index_name string, source_label string, sector string, "
    "downloaded_on date, currency string, downloaded_at timestamp"
)
CHECKED_SCHEMA = (
    PRICE_SCHEMA + ", raw_close double, raw_dividends double, status string, reason string"
)


def landing_stream(folder: str, schema: str):
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "csv")
        .option("header", "true")
        .schema(schema)
        .load(f"{LANDING}/{folder}")
    )


@dp.table(name="bronze_prices", comment="Every downloaded price row")
def bronze_prices():
    return landing_stream("prices", PRICE_SCHEMA)


@dp.table(name="bronze_macro", comment="Every downloaded macro row")
def bronze_macro():
    return landing_stream("macro", MACRO_SCHEMA)


@dp.table(name="bronze_universe", comment="Constituent lists with their download date")
def bronze_universe():
    return landing_stream("universe", UNIVERSE_SCHEMA)


def merged(name: str, source: str, keys: list[str]) -> None:
    """Upsert on the keys: the most recently downloaded row wins."""
    dp.create_streaming_table(
        name, expect_all_or_drop={"has_keys": " AND ".join(f"{k} IS NOT NULL" for k in keys)}
    )
    dp.create_auto_cdc_flow(
        target=name,
        source=source,
        keys=keys,
        sequence_by=F.col("downloaded_at"),
        stored_as_scd_type=1,
    )


merged("silver_prices_merged", "bronze_prices", ["ticker", "date"])
merged("silver_macro", "bronze_macro", ["series", "date"])


@dp.materialized_view(comment="Today's FTSE 350 without investment funds (latest saved list)")
def silver_universe():
    universe = spark.read.table("bronze_universe")
    # A join, not an action: pipeline functions are analysed before the tables have rows.
    latest = universe.agg(F.max("downloaded_at").alias("downloaded_at"))
    return universe.join(latest, "downloaded_at", "leftsemi")


@dp.materialized_view(comment="Every price row with its cleaning status")
def silver_prices_checked():
    stocks = spark.read.table("silver_universe").select("ticker", F.lit(True).alias("is_stock"))
    frame = spark.read.table("silver_prices_merged").join(stocks, "ticker", "left")
    columns = [f.split()[0] for f in CHECKED_SCHEMA.split(", ")]

    def check(group):
        is_stock = bool(group["is_stock"].notna().any())
        return cleaning.check_prices(group.drop(columns="is_stock"), is_stock)[columns]

    return frame.groupBy("ticker").applyInPandas(check, schema=CHECKED_SCHEMA)


@dp.materialized_view(comment="Clean daily prices")
@dp.expect_all_or_fail({"positive_close": "close > 0", "has_keys": "ticker IS NOT NULL"})
def silver_prices():
    return spark.read.table("silver_prices_checked").where("status != 'dropped'")


@dp.materialized_view(comment="Every repaired or dropped price row")
def quarantine_prices():
    return spark.read.table("silver_prices_checked").where("status != 'ok'")


@dp.materialized_view(comment="Counts of repaired and dropped rows by reason")
def quarantine_counts():
    return (
        spark.read.table("quarantine_prices")
        .groupBy("status", "reason")
        .agg(F.count("*").alias("rows"), F.countDistinct("ticker").alias("tickers"))
    )


@dp.materialized_view(comment="Fails the run if a stock-day appears twice")
@dp.expect_or_fail("one_row_per_ticker_day", "copies = 1")
def check_duplicates():
    return (
        spark.read.table("silver_prices")
        .groupBy("ticker", "date")
        .agg(F.count("*").alias("copies"))
    )


@dp.materialized_view(comment="One row per stock and trading day, with sector and daily return")
@dp.expect("plausible_return", "return_1d IS NULL OR abs(return_1d) < 0.5")
def gold_prices_daily():
    members = spark.read.table("silver_universe").select(
        "ticker", "company", "index_name", "sector", "currency"
    )
    silver = spark.read.table("silver_prices")
    stocks = silver.join(members.select("ticker", "currency"), "ticker")
    columns = [f.split()[0] for f in CHECKED_SCHEMA.split(", ")]

    # Pence stocks pass through. The few others are converted with their currency's daily rate.
    pence = stocks.where("currency = 'GBp'").select(columns)
    pairs = spark.createDataFrame(list(FX_TICKERS.items()), "currency string, ticker string")
    # New column names, otherwise Spark sees an ambiguous self-join of silver_prices.
    rates = silver.join(pairs, "ticker").select(
        "currency", F.col("date").alias("rate_date"), F.col("close").alias("rate")
    )

    def convert(group, fx):
        currency = group["currency"].iloc[0]
        fx = fx.rename(columns={"rate_date": "date", "rate": "close"})
        return pd.concat(
            [gold.to_sterling(one, fx, currency)[columns] for _, one in group.groupby("ticker")]
        )

    converted = (
        stocks.where("currency != 'GBp'")
        .groupBy("currency")
        .cogroup(rates.groupBy("currency"))
        .applyInPandas(convert, schema=CHECKED_SCHEMA)
    )
    schema = CHECKED_SCHEMA + ", price_return_1d double, return_1d double"

    def returns(group):
        return gold.stock_days(group)

    out = pence.unionByName(converted).groupBy("ticker").applyInPandas(returns, schema=schema)
    return out.drop(*INTERNAL_COLUMNS).join(members, "ticker")


@dp.materialized_view(comment="UK indices and US markets, with the date each value became usable")
def gold_market_daily():
    frame = spark.read.table("silver_prices").where(
        F.col("ticker").isin(INDEX_TICKERS + US_TICKERS)
    )
    schema = CHECKED_SCHEMA + ", return_1d double, published_date date"
    lagged = set(US_TICKERS)

    def days(group):
        return gold.market_days(group, lagged=group["ticker"].iloc[0] in lagged)

    out = frame.groupBy("ticker").applyInPandas(days, schema=schema)
    return out.drop(*INTERNAL_COLUMNS)


@dp.materialized_view(comment="Macro series keyed by observation date, with publication date")
@dp.expect_all_or_fail({"published_on_or_after_observation": "published_date >= date"})
def gold_macro():
    return spark.read.table("silver_macro").drop("downloaded_at")
