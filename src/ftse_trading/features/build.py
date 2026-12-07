"""Local feature build and as-of assembly (run-from-file regime).

`uv run python -m ftse_trading.features.build` reads the gold parquet in data/interim/ and writes
features_stock, features_macro and targets there. `load_training` joins them.
"""

import argparse
from pathlib import Path

import pandas as pd

from ftse_trading.features import cross, macro, sets, stock, targets

DATA = Path("data/interim")
CROSS_INPUTS = ["growth_20d", "growth_60d", "growth_250d", "vol_60d"]


def build_features(
    prices: pd.DataFrame, market: pd.DataFrame, macro_rows: pd.DataFrame
) -> dict[str, pd.DataFrame]:
    ftas = market.loc[market["ticker"] == "^FTAS", ["date", "close"]]
    features, labels = [], []
    for _, group in prices.groupby("ticker"):
        features.append(
            stock.stock_features(group, ftas).astype(dict.fromkeys(stock.NUMERIC, "float32"))
        )
        labels.append(targets.targets(group, ftas))
    per_stock = pd.concat(features, ignore_index=True)
    sectors = prices[["ticker", "sector"]].drop_duplicates()
    per_stock = per_stock.merge(sectors, on="ticker", how="left")
    compared = cross.cross_features_all(per_stock[["date", "sector", *CROSS_INPUTS]])
    per_stock = pd.concat([per_stock, compared], axis=1)
    return {
        "features_stock": per_stock,
        "features_macro": macro.macro_features(macro_rows, market),
        "targets": pd.concat(labels, ignore_index=True),
    }


def assemble(
    stock_rows: pd.DataFrame, macro_rows: pd.DataFrame, labels: pd.DataFrame | None = None
) -> pd.DataFrame:
    """As-of join: each (ticker, date) takes the latest macro row published on or before it."""
    left = stock_rows.assign(_date=pd.to_datetime(stock_rows["date"]))
    right = macro_rows.drop(columns="market").assign(
        _date=pd.to_datetime(macro_rows["published_date"])
    )
    joined = pd.merge_asof(
        left.sort_values("_date", kind="stable"),
        right.drop(columns="published_date").sort_values("_date"),
        on="_date",
        direction="backward",
        allow_exact_matches=True,
    ).drop(columns="_date")
    joined = sets.add_derived(joined)
    if labels is not None:
        joined = joined.merge(labels, on=["ticker", "date"], how="left", validate="one_to_one")
    return joined.sort_values(["ticker", "date"]).reset_index(drop=True)


def load_training(
    data_dir: Path = DATA, start: str | None = None, columns: list[str] | None = None
) -> pd.DataFrame:
    """The training set from saved parquet, optionally from a date and with only some columns."""
    stock_rows = pd.read_parquet(data_dir / "features_stock.parquet")
    if start:
        stock_rows = stock_rows[pd.to_datetime(stock_rows["date"]) >= pd.Timestamp(start)]
    out = assemble(
        stock_rows,
        pd.read_parquet(data_dir / "features_macro.parquet"),
        pd.read_parquet(data_dir / "targets.parquet"),
    )
    return out if columns is None else out[columns]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA)
    data_dir = parser.parse_args().data_dir
    tables = build_features(
        *(
            pd.read_parquet(data_dir / f"{name}.parquet")
            for name in ["gold_prices_daily", "gold_market_daily", "gold_macro"]
        )
    )
    for name, frame in tables.items():
        frame.to_parquet(data_dir / f"{name}.parquet", index=False)
        print(f"{name}: {len(frame)} rows, {frame.shape[1]} columns")


if __name__ == "__main__":
    main()
