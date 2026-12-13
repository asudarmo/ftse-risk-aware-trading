"""Daily run from saved files: score, update the paper portfolio, check health and message.

Run after the download and feature steps. `--fit` refits the live models first (a person decides).
Needs data/interim/ from `ftse_trading.data.local` and `ftse_trading.features.build`.
"""

import argparse
import datetime as dt
from pathlib import Path

import pandas as pd

from ftse_trading.models import data, final
from ftse_trading.monitoring import checks, telegram
from ftse_trading.signals import daily
from ftse_trading.simulation import run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data/interim"))
    parser.add_argument("--fit", action="store_true", help="refit the live models first")
    parser.add_argument("--send", action="store_true", help="send the Telegram message")
    args = parser.parse_args()
    data_dir = args.data_dir

    bundle = final.fit_live(data_dir) if args.fit else final.load_live(data_dir)
    today, sheet, _ = daily.run_day(data_dir, bundle)
    daily.publish(sheet)

    macro = pd.read_parquet(data_dir / "features_macro.parquet", columns=["published_date"])
    health = checks.freshness(
        pd.Timestamp(today["date"].iloc[0]),
        checks.latest_published(macro["published_date"], pd.Timestamp(dt.date.today())),
        pd.Timestamp(dt.date.today()),
    )
    walkforward = pd.read_parquet(
        data_dir / "walkforward.parquet",
        columns=[
            "date",
            data.TARGET,
            data.WORST,
            "random_forest_walkforward",
            "probability_walkforward",
        ],
    )
    health.update(checks.recent_quality(walkforward))
    market = run.load_market(data_dir)
    health["rate_regime_rising"] = bool(market["rising"].iloc[-1] == 1)
    year = pd.Timestamp(today["date"].iloc[0]).year
    recent = data.load(data_dir, f"{year}-01-01", f"{year}-12-31")
    recent = recent[recent["date"] == today["date"].iloc[0]]
    training = data.load(data_dir, "2010-01-01", "2016-12-31", only_dates=None).sample(
        50_000, random_state=7
    )
    health.update(checks.drift(data_dir, recent, training))
    pd.DataFrame([health]).to_csv("outputs/monitoring_latest.csv", index=False)

    message = telegram.build_message(sheet, health, str(today["date"].iloc[0].date()))
    if args.send:
        telegram.send(message)
    else:
        print(message)


if __name__ == "__main__":
    main()
