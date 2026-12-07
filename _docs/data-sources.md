# Data sources

One section per source: what it provides, how it is downloaded, units, update frequency, publication lag and
how to get the publication date. Row counts by layer are added in M2.

All facts below were checked on 5 Dec 2026 (a Saturday) with `uv run python -m ftse_trading.data.sample`,
unless a line says otherwise. Samples are saved under `data/raw/`, which is not committed. The sample tables
below show what the sources held on that day. The pipeline row counts are further down.

No Yahoo-derived data (prices, returns or features) is published. Only results are. See the README.

## yfinance

- **Call:** `yf.Ticker(ticker).history(period="max", auto_adjust=False)` in `data/prices.py`
- **Fields:** open, high, low, close, adjusted close, volume, dividends, stock splits
- **Warning:** the adjusted close is wrong for most London dividends (see the known limits of the gold prices)
- **Update frequency:** daily
- **Publication lag:** the London close is available the same evening. On 5 Dec the latest row was 4 Dec
- **Publication date:** the trade date itself

| Ticker | Content | Earliest date | Rows | Unit | 100× jumps |
|---|---|---|---|---|---|
| LLOY.L | Lloyds Banking Group | 28 Dec 1995 | 7,901 | GBp (pence) | 0 |
| AV.L | Aviva | 1 Jul 1988 | 9,855 | GBp (pence) | 0 |
| ^FTAS | FTSE All-Share | 11 Feb 1980 | 11,835 | GBP (index points) | 0 |
| ^FTSE | FTSE 100 | 3 Jan 1984 | 10,845 | GBP (index points) | 0 |
| ^FTMC | FTSE 250 | 31 Dec 1985 | 10,343 | GBP (index points) | 0 |

Things M2 must handle:

- **Unit glitches are real.** A wider check of today's 350 constituents from 2004 (a one-off run) found day-on-day
  moves of about 100× or more in CLDN.L, FRAS.L, MEGP.L, PNL.L, PPH.L and ROSE.L, and one more in BGEO.L that
  did not appear when the ticker was downloaded again. MEGP.L and ROSE.L switch to pounds for a few days and
  back.
- **Rows before listing.** FRAS.L has placeholder prices that jump by about 40 times in its listing month. Rows
  like this look unreliable and need a rule.
- **Index volume** is zero on many days, so volume features must not be built from the indices.
- Zero-volume days also occur in stocks (1,814 for AV.L, mostly in its early history).

Added in M3:

- **Exchange rates:** `GBPUSD=X` and `GBPEUR=X`. Yahoo's daily value is taken near midnight London time at the
  start of its date, so a price is converted with the last rate dated before it. This converts CPG.L and IHG.L
  (quoted in dollars) and BCG.L and MTLN.L (quoted in euros) to pence
- **Total-return benchmark:** `FTAL.L`, the State Street SPDR FTSE UK All Share UCITS ETF (accumulating, in
  pounds, from February 2012). Its returns are net of fund fees

## FRED

- **Endpoint:** `https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10` (no API key)
- **Series:** DGS10, the US 10-year Treasury yield, as the sample course series
- **Earliest date:** 2 Jan 1962 · **Rows:** 16,215 · **Unit:** per cent · **Frequency:** daily
- **Publication lag:** on 5 Dec the latest value was for 3 Dec
- **Publication date:** not in the CSV. The ALFRED vintage dates need a free API key. Without one, a fixed lag
  applies: two weekdays (DGS2 and DGS10), which is what a live run sees from FRED after the London close
- **Look-ahead rule:** the US and global market tickers from yfinance (S&P 500, VIX, Brent, gold and the
  exchange rates) are lagged by one trading day
- **Access note:** FRED closed the connection when the request sent a custom User-Agent, so the code sends the
  default one

## Bank of England database

Bank Rate and SONIA come from the database CSV endpoint. Gilt yields come from the yield-curve spreadsheets,
because the database series found in M1 start at 5 years and the 2-year yield is only in the spreadsheets.

- **Database endpoint:** `https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp?csv.x=yes`
  with `SeriesCodes`, `Datefrom` and `Dateto`
- **Spreadsheets:** `https://www.bankofengland.co.uk/-/media/boe/files/statistics/yield-curves/` with
  `glcnominalddata.zip` (history to the end of last month, 39 MB) and `latest-yield-curve-data.zip` (current
  month). Sheet "4. spot curve" (older files "4. nominal spot curve"), columns for 2 and 10 years

| Series | Code or location | Earliest date | Latest on 5 Dec | Unit | Publication date rule |
|---|---|---|---|---|---|
| Bank Rate | IUDBEDR | 2 Jan 1975 | 3 Dec | per cent | One weekday later |
| SONIA | IUDSOIA | 2 Jan 1997 | 2 Dec | per cent | Two weekdays later |
| 2-year nominal gilt, zero coupon | spot curve spreadsheet | 2 Jan 1979 | 3 Dec | per cent | One weekday later |
| 10-year nominal gilt, zero coupon | spot curve spreadsheet | 2 Jan 1979 | 3 Dec | per cent | One weekday later |

- **Frequency:** daily, business days
- **Publication date:** not in the files. The rules above give the backtest what a live run sees after the
  London close. At 18:10 on Monday 7 Dec the database and curve files reached Friday 4 Dec for Bank Rate and
  the gilt yields, and Thursday 3 Dec for SONIA
- The gilt history parses to 12,111 days from 2 Jan 1979 to 30 Nov 2026, with no duplicate dates
- IUDSNPY and IUDMNPY (5-year and 10-year par yields, from 1993) also download, but were one day behind the
  spreadsheet and have no 2-year equivalent

## ONS

- **Endpoint:** `https://www.ons.gov.uk/economy/inflationandpriceindices/timeseries/l55o/mm23/data` (JSON)
- **Series:** L55O, CPIH annual rate, dataset MM23
- **Earliest date:** Jan 1989 · **Rows:** 454 months to Oct 2026 · **Unit:** per cent, change over 12 months
- **Frequency:** monthly
- **Publication lag:** around the middle of the following month. October 2026 was released on 18 Nov 2026
- **Publication date:** the JSON lists past snapshots in `versions`. Each snapshot's own `releaseDate`, read as
  a London date, is the day its contents were published, and the first snapshot that contains a month gives that
  month's publication date. The timestamp in the `versions` list is when the snapshot was replaced, one release
  later (corrected in M2). The monthly `updateDate` field is the latest revision, so it must not be used
- **Used from M2:** CPI (D7G7) instead of CPIH, for the whole period. Months before 2016 are dated at the end of
  the following month. From 2016 the lag is 41 to 72 days after the first day of the month
- Monthly GDP is not used. It was first published in 2018, earlier months were calculated afterwards and it
  is heavily revised (decided on 7 Dec)

## FTSE 350 constituents

The choice is made at gate 1. Possible sources:

| Source | ICB sector | History | Survivorship-bias limit | Access |
|---|---|---|---|---|
| Wikipedia FTSE 100 and FTSE 250 pages, today | Yes, labels need cleaning | Today only | Only today's survivors | Scripted, free (CC BY-SA) |
| Wikipedia page revisions | Partly | FTSE 100 with tickers from 2015 or earlier (not 2012) · FTSE 250 from end 2018 (not Jan 2017) | Cannot cover the 2005–16 training period · tickers that later changed or delisted often have no prices | Scripted, free, rate limited |
| FTSE Russell and LSEG constituent files and review notices | ICB is their own classification | Review notices record changes | Best source of true membership | Licensed. Not tested for scripted download |
| London Stock Exchange website | Not checked | Today only | Only today's survivors | Page is built by JavaScript. No simple download |
| ETF holdings (for example iShares) | Not checked | Today only | Only today's survivors | A direct CSV request returned a web page |

Evidence from one-off runs on 5 Dec:

- Today's lists hold 100 and 250 tickers, and all 350 have yfinance prices
- Rows from Jan 2005: 1,636,056. From 2004: 1,693,396. 225 of the 350 have history from Jan 2005
- Of the 350 tickers listed in early 2022, 276 (79%) have yfinance prices today. Of the FTSE 100 in early 2017,
  68 of 100 do. Some of the gap may be renamed tickers rather than delistings (not checked)
- 83 of the 350 are investment funds by their sector label. The other 267 give 1,224,285 rows from 2005
- The FTSE 250 table mixes old and new ICB labels (66 distinct values), so M2 needs a sector mapping

## Reachability from Databricks Free Edition

Tested on 5 Dec 2026 with the `ftse-feasibility` job (serverless, environment version 4, Python 3.12). One run
each, so it does not show how stable the access is over time.

| Check | Result |
|---|---|
| yfinance, five sample tickers | Pass |
| yfinance, full history of 350 tickers from 2005 | Pass · 350 tickers · 1,636,056 rows · 58 seconds |
| FRED CSV | Pass |
| Bank of England database, current-month spreadsheet and 39 MB history archive | Pass |
| ONS JSON | Pass |
| Wikipedia constituent pages | Pass |
| GitHub API, Hugging Face API, Telegram API (read requests only) | Pass |
| `pip install TA-Lib` | Pass · 0.8.4 installs and imports, no system library needed |
| Time series feature table and `create_training_set` as-of join | Pass · same result as pandas `merge_asof` |
| Job triggered by file arrival in a Volume | Pass · run started within about 40 seconds of the upload |

The as-of test used publications on 7 and 14 Jan and labels on 6, 7, 13, 14 and 20 Jan. Both methods returned
empty, 3.1, 3.1, 3.4, 3.4, so a value published on the prediction date is used that day.

## Row counts by layer

A full refresh and daily run of the `ftse-daily` job on 7 Dec 2026, with the M3 changes. The job appends these
counts to `ops_row_counts` on every run. The local mode gave the same silver, gold and feature counts.

| Layer | Table | Rows |
|---|---|---|
| Bronze | bronze_prices (every downloaded row, including repeats) | 1,419,689 |
| Bronze | bronze_macro | 36,515 |
| Bronze | bronze_universe | 257 |
| Silver | silver_prices_merged (one row per ticker and date) | 1,281,560 |
| Silver | silver_prices | 1,271,933 |
| Silver | quarantine_prices (repaired or dropped) | 9,714 |
| Silver | silver_macro | 36,445 |
| Gold | gold_prices_daily (257 stocks, 2004 to 7 Dec 2026) | 1,216,791 |
| Gold | gold_market_daily (indices, tracker, US and global markets, exchange rates) | 55,142 |
| Gold | gold_macro | 36,445 |
| Features | features_stock_daily | 1,216,791 |
| Features | features_macro_daily | 6,285 |
| Features | targets | 1,216,791 |

The quarantine breakdown below is from the 6 Dec build, which had the same total.

| Quarantine reason | Rows | Tickers |
|---|---|---|
| Runs of 5 or more stale placeholder prices (dropped) | 4,786 | 34 |
| Placeholder rows before the first trade (dropped) | 2,962 | 163 |
| Rows before a listing break (dropped, BGEO and FRAS) | 1,879 | 2 |
| Implausible dividend (set to zero) | 55 | 8 |
| Low or high far from the close (repaired) | 25 | up to 22 |
| 100 times unit switch (repaired) | 7 | 2 |

## Known limits of the gold prices

- **Dividends.** Yahoo's adjusted close applies about 1% of most London dividends (median over 8,734 ex-dividend
  days), so gold rebuilds `adj_close` and `return_1d` from the close and the dividend. Some dividends below the
  10% threshold may still be wrong, for example Galliford Try's history looks overstated
- **Benchmark basis.** `^FTAS` is a price index. Gold stock tables hold `return_1d` (with dividends) and
  `price_return_1d` (without), so the target can compare like with like (gate 2)
- **Currency.** The four stocks quoted in dollars or euros are converted to pence with the previous day's rate.
  The rate is not the rate at the London close, so their daily returns carry some timing noise
- **Stale runs are judged with hindsight.** A run of placeholder prices is dropped once it reaches 5 days, so a
  live run keeps its first days for a while. This can shift sector averages and ranks slightly on those days
- **Empty columns.** No stock is in the automobiles sector, so its dummy and interaction columns are always zero
- **Large moves.** 28 daily moves above 50% remain. They have not all been checked
- **Smaller bad ticks.** Some lows and highs within the 5 times limit look wrong (for example a TSCO.L low in
  March 2025 far below its close). Any stop-loss test must not rely on them unchecked

## Rules for M3 features, from QA

- Use returns and ratios, never the level of `adj_close`. It is anchored on the latest close, so each new
  dividend rescales all earlier values. `close` is also restated after later splits
- Divide price-unit indicators (MACD, ATR and similar) by price
- Do not mix open, high or low (not dividend-adjusted) with `adj_close`
- Dropped stale prices leave gaps (149 rows follow a gap of more than 10 days, and SMWH.L has one of 732 days).
  The return across a gap covers the whole gap, so features and targets must check dates, not only count rows

The feature descriptions are in `_docs/data-dictionary.md`.
