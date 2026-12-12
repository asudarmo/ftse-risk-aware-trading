# Reference files for reproducing the results

These files let you reproduce the published run without a frozen copy of any price data.

## ftse350_universe.csv

The FTSE 100 and FTSE 250 constituents used in this project: 257 companies after removing investment funds, with
a cleaned sector, the quote currency and the day it was downloaded (7 Dec 2026). The tickers, company names and
index membership come from the Wikipedia pages "FTSE 100 Index" and "FTSE 250 Index". Wikipedia text is
available under the Creative Commons Attribution-ShareAlike 4.0 licence (CC BY-SA 4.0). The authors are listed in
each page's history. This file is shared under the same licence. The sector mapping is our own work.

`uv run python -m ftse_trading.data.local --download` uses this list on a first run, so everyone starts from the
same companies. Add `--refresh-universe` to download today's list instead.

## download_fingerprint.csv

One row per ticker and per macro series, up to 7 Dec 2026: the number of rows, the first and last date, and
three checksums. One covers the raw prices, volumes and splits except the last 3 days. One covers those last 3
days, which Yahoo restates. One covers dividends, which Yahoo also restates. There are no price values in the
file.

To check your own download:

```
uv run python -m ftse_trading.data.local --download --end-date 2026-12-07
uv run python scripts/check_download.py
```

The script lists every ticker or series that differs and says what differs. It separates expected revisions
(restated dividends, restated latest days, two futures series, an extra day on markets that close after London)
from anything that needs a look, such as a missing ticker, a row gap or changed history.
