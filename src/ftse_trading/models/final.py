"""The models used for live signals, fitted on everything labelled so far.

`uv run python -m ftse_trading.models.final` fits the random forest (the gate 6 return model) and
the tail-risk model on every fifth date with labels known before the latest date, and saves them to
data/interim/models/. A person runs it, about once a year, like the walk-forward refits.
"""

import argparse
from pathlib import Path

import joblib
import pandas as pd

from ftse_trading.features import sets
from ftse_trading.models import data
from ftse_trading.models.train import fit
from ftse_trading.models.walkforward import (
    RF_PARAMS,
    TAIL_COLUMNS,
    TAIL_PARAMS,
    forest_spec,
    load_pool,
)
from ftse_trading.risk import tail

MODEL_FILE = "models/live_models.joblib"


def latest_date(data_dir: Path) -> pd.Timestamp:
    dates = pd.read_parquet(data_dir / "features_stock.parquet", columns=["date"])["date"]
    return pd.Timestamp(dates.max())


def fit_live(data_dir: Path) -> dict:
    cutoff = latest_date(data_dir)
    pool = load_pool(data_dir, [])
    rows = data.training_rows(pool, str(cutoff.date()), every=1)
    bundle = {
        "return_model": fit(forest_spec(sets.FEATURES), RF_PARAMS, rows),
        "tail_model": tail.TailModel(TAIL_COLUMNS, **TAIL_PARAMS).fit(rows),
        "return_columns": list(sets.FEATURES),
        "trained_through": str(cutoff.date()),
        "fitting_rows": int(len(rows)),
    }
    path = data_dir / MODEL_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, path)
    return bundle


def load_live(data_dir: Path) -> dict:
    return joblib.load(data_dir / MODEL_FILE)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/interim"))
    bundle = fit_live(parser.parse_args().data_dir)
    print(f"fitted through {bundle['trained_through']} on {bundle['fitting_rows']} rows")


if __name__ == "__main__":
    main()
