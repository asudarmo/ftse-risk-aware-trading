"""Compare your download with the published row counts and checksums (no values).

Run after `uv run python -m ftse_trading.data.local --download --end-date 2026-12-07`:
`uv run python scripts/check_download.py`
"""

from ftse_trading.data.fingerprint import main

if __name__ == "__main__":
    main()
