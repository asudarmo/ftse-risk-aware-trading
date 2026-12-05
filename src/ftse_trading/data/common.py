"""Shared download helpers: retries and saving raw files."""

import time
from collections.abc import Callable
from pathlib import Path

import pandas as pd
import requests

# Generic client name. FRED drops requests with a custom User-Agent, so it is not set by default.
USER_AGENT = "ftse-research/0.1"


def retry[T](func: Callable[[], T], tries: int = 4, wait: float = 2.0) -> T:
    """Call func, retrying with a doubling wait. Re-raise the last error."""
    for attempt in range(1, tries + 1):
        try:
            return func()
        except Exception:
            if attempt == tries:
                raise
            time.sleep(wait * 2 ** (attempt - 1))
    raise ValueError("tries must be at least 1")


def fetch(url: str, headers: dict | None = None, tries: int = 4) -> requests.Response:
    """GET a URL with retries. HTTP error codes count as failures."""

    def once() -> requests.Response:
        response = requests.get(url, headers=headers, timeout=90)
        response.raise_for_status()
        return response

    return retry(once, tries=tries)


def save_raw(frame: pd.DataFrame, name: str, out_dir: Path) -> int:
    """Write a frame to CSV, print and return its row count. An empty frame is an error."""
    if frame.empty:
        raise ValueError(f"{name}: no rows downloaded")
    out_dir.mkdir(parents=True, exist_ok=True)
    frame.to_csv(out_dir / f"{name}.csv", index=False)
    print(f"{name}: {len(frame)} rows")
    return len(frame)
