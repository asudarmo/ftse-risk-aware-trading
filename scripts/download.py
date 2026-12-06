"""Job task: download every source into the landing Volume (backfill first, then daily)."""

import argparse
import sys
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--src", required=True)
parser.add_argument("--landing", type=Path, required=True)
parser.add_argument("--mode", choices=["auto", "backfill", "daily"], default="auto")
args = parser.parse_args()
sys.path.insert(0, args.src)

from ftse_trading.data import ingest  # noqa: E402

print(ingest.run(args.landing, args.mode))
