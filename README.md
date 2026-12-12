# FTSE 350 Strategy with Rate Regimes and a Tail-Risk Overlay

Capstone project for the DataTalksClub Stock Market Analytics Zoomcamp 2026.

The project predicts which FTSE 350 stocks will beat the FTSE All-Share over the next 20 trading days, adds
Bank of England rate and gilt-curve features, and sizes positions with an actuarial-style model of large
losses. It runs on Databricks Free Edition, and locally from files that you download yourself.

**This is a research project. It is not investment advice and places no real orders.** The strategy did not
beat its benchmark on the test period (see the results below).

## Results in brief

**Most of the apparent return came from survivorship bias.** The universe is today's FTSE 350 without investment
funds. On January 2022 members only (196 of 350 with prices), the chosen strategy's test CAGR falls to about
zero, and the test CAGR falls for 12 of 16 strategies. The benchmark is not affected. The true effect may be
larger. Of the 154 members without prices, 54 are investment funds, which the main run also excludes, but 100
are no longer in the indices and have no prices, so delisted losers are missing from both runs. The rerun uses
only operating companies, so it treats funds like the main run.

**The chosen strategy** (chosen in advance, on validation, by Sharpe ratio) is the random forest, refitted every
year, with a stop-loss at a 10% fall, position sizes cut by expected loss, and fewer new positions while Bank
Rate rises (sim4). On the test period (from February 2022) it has a smaller drawdown than the total-return
benchmark FTAL.L but a lower CAGR and a lower Sharpe ratio (5.2% against 10.7%, and 0.63 against 0.87). It does
not reach the level of profitability that the course treats as exceptional. It is invested on average 40% of
days on validation and 37% on test. Against FTAL.L held at the same average exposure (the rest in cash), the
strategy earned slightly more on test (CAGR 5.2% against 4.0%) but with a deeper drawdown (-10.8% against -5.0%)
and a lower Sharpe ratio (0.63 against 0.87). It does not beat the benchmark on that comparison. On validation
it was ahead on all three (CAGR 6.6% against 2.4%, Sharpe 0.85 against 0.39, drawdown -11.7% against -15.6%).

**All 16 strategies.** The best strategy on test ranked fifth on validation, so rankings are unstable when the
signal is this weak. Every strategy pays 0.7% for a round trip.

| Validation rank | Model | Fit | Strategy | Validation Sharpe | Test CAGR | Test Sharpe | Test max drawdown |
|---|---|---|---|---|---|---|---|
| 1 (chosen) | Random forest | walk-forward | sim4 | 0.85 | 5.2% | 0.63 | -10.8% |
| 2 | Random forest | walk-forward | sim1 | 0.79 | 9.8% | 0.58 | -29.0% |
| 3 | Random forest | fixed | sim4 | 0.79 | 7.1% | 0.54 | -18.4% |
| 4 | Random forest | walk-forward | sim3 | 0.76 | 6.6% | 0.66 | -14.9% |
| 5 | Random forest | fixed | sim3 | 0.66 | 14.5% | 0.84 | -19.9% |
| 6 | Random forest | fixed | sim1 | 0.66 | 11.8% | 0.65 | -24.3% |
| 7 | One-signal baseline | fixed | sim1 | 0.45 | 8.5% | 0.42 | -38.2% |
| 8 | One-signal baseline | walk-forward | sim1 | 0.45 | 8.5% | 0.42 | -38.2% |
| 9 | One-signal baseline | walk-forward | sim2 | 0.37 | 7.7% | 0.40 | -43.1% |
| 10 | One-signal baseline | fixed | sim2 | 0.37 | 8.8% | 0.43 | -37.6% |
| 11 | One-signal baseline | walk-forward | sim3 | 0.32 | 3.3% | 0.49 | -10.1% |
| 12 | One-signal baseline | fixed | sim3 | 0.29 | 4.1% | 0.60 | -9.8% |
| 13 | One-signal baseline | walk-forward | sim4 | 0.26 | 3.0% | 0.52 | -6.8% |
| 14 | One-signal baseline | fixed | sim4 | 0.23 | 3.7% | 0.62 | -6.6% |
| 15 | Random forest | walk-forward | sim2 | 0.00 | 0.0% | 0.00 | 0.0% |
| 16 | Random forest | fixed | sim2 | -0.13 | -1.2% | -0.35 | -10.6% |
| n/a | FTAL.L total return | n/a | n/a | 0.39 | 10.7% | 0.87 | -13.2% |

Other findings:

- The return signal is weak. No model clearly beats a one-signal baseline (relative 20-day return within the
  sector) on validation, so the baseline is the model for threshold strategies. The random forest, the course
  model, is used for top-k strategies.
- Bank of England features did not improve the return model (XGBoost with and without them) or the tail-risk
  model, including after replacing the levels with 3 and 6 month changes and the position within the trailing
  3-year range.
- XGBoost looked best in the tuning folds and worst on test, a sign of overfitting to the training era with a
  weak signal.
- The tail-risk model (a 10% fall within 20 days, which is also the stop-loss level) ranks stocks well, with a
  daily AUC of about 0.7. The full model adds a small steady gain over volatility alone. Daily AUC on validation
  is 0.695 against 0.650 for 20-day volatility (a gain of 0.046) and 0.682 for 60-day volatility (a gain of
  0.013). Most of the ranking comes from volatility.
- The tail model's test A/E (actual against expected large losses) is 1.07, slightly more large losses than
  expected, which is consistent with survivorship bias.
- Turnover counts buys plus sells against average equity, so replacing the whole portfolio every month is 24
  times a year.
- Test results were viewed before some design changes were made (rank features, macro changes, walk-forward
  refits, low-turnover rules). Every variant is chosen on validation only.

## Problem and product

A UK equity investor wants to know, after each London close, which FTSE 350 stocks are likely to beat the FTSE
All-Share over the next 20 trading days, and which of them carry a high risk of a large loss over the same
period. UK interest rates moved sharply in 2022 and 2023, and banks, insurers and property companies react to
rates in different ways. So the project tests whether Bank of England rate and gilt-curve features add value to
the price-based features taught in the course. The answer, in this data, is that they do not.

The product is a daily signal sheet and a paper portfolio. Nothing is traded.

## Data and licensing

| Source | Content | Used for |
|---|---|---|
| Yahoo Finance (yfinance) | Daily prices, volume and dividends for 257 stocks, the FTSE indices, the FTSE All-Share total-return tracker FTAL.L, US and commodity series, exchange rates | Features, targets, simulation |
| Bank of England | Bank Rate, SONIA, gilt yield curve | Rate and gilt features |
| FRED | US 2-year and 10-year Treasury yields | Course-style macro features |
| ONS | CPI and CPIH inflation | Real rate features |
| Wikipedia | FTSE 100 and FTSE 250 members, today and in January 2022 | Universe and the survivorship check |

The universe is today's FTSE 350 without investment funds (257 stocks), with a gold table of about 1.2 million
stock-days. Every macro series is joined on its publication date, with fixed lags where the true date is not
public, so a backtest sees what a live run would have seen. Details and row counts are in
`_docs/data-sources.md`, and the feature list is in `_docs/data-dictionary.md`.

Prices come from Yahoo Finance through yfinance, for non-commercial research only. **No Yahoo-derived data
(prices, returns or features) is published here.** You create your own files with one download. The repository
publishes only results, which are metrics, growth charts and signal history. Production use would need a
licensed data vendor.

## Method

- **Target.** A stock beats the FTSE All-Share if its 20-trading-day price return is higher. Train is 2005 to
  2016, validation February 2017 to 2021, test February 2022 onwards, with gaps of 20 trading days.
- **Features.** 255 features, 119 of them new beyond the course set (price risk, volume, index-relative,
  sector-relative, UK rates and gilt curve, inflation, rate regime, sector by rate interactions). All are
  point-in-time.
- **Return models.** A base rate, a one-signal baseline, logistic regression, decision tree, random forest and
  XGBoost, tuned on expanding-window folds inside the training period and tracked in MLflow. The best daily
  AUC on validation is 0.52 and on test 0.51, so the signal is weak.
- **Tail-risk overlay.** An event is a close at least 10% below today's dividend-adjusted close within 20
  trading days. Frequency is a logistic regression (a binomial GLM). Severity is a gamma GLM for the loss beyond
  10%, with losses capped at 100%. Expected loss is frequency times (10% plus the expected excess), an
  excess-of-loss layer above a 10% deductible. The same 10% level is the stop-loss.
- **Strategies.** sim1 buys the top 5 by the return model. sim2 adds a probability threshold. sim3 adds the stop,
  skips the riskiest tenth by expected loss and sizes positions down as expected loss rises. sim4 also cuts new
  positions while Bank Rate is rising. Each runs for the one-signal baseline and the random forest, fixed and
  refitted every year.
- **Simulation.** Day by day, with dividends reinvested, orders at the close after the signal, 0.5% stamp duty
  plus 0.1% on purchases and 0.1% on sales, stops on closes only, at most 5 positions and a decision every 20
  trading days. Every setting is chosen on validation. The benchmark is the total-return tracker FTAL.L, never
  the price index.

Every data, model and strategy choice, with the alternatives, is in `_docs/decisions.md`. Notebooks explain each
step. Start with `notebooks/00_workflow.ipynb`.

## How to run it

Two regimes share one Python package (`src/ftse_trading/`). Install with `uv sync`.

**Run from file.** Download your own copy once, then everything else reads your saved files.

```
uv run python -m ftse_trading.data.local --download   # your own download, then silver and gold files
uv run python -m ftse_trading.features.build          # features and targets
uv run python -m ftse_trading.models.train            # return models (about 20 minutes)
uv run python -m ftse_trading.risk.report             # tail-risk model and calibration
uv run python -m ftse_trading.models.walkforward      # variants, windows and predictions (about 40 minutes)
uv run python -m ftse_trading.simulation.run          # sim1 to sim4
uv run python -m ftse_trading.simulation.deepdive     # comparison, charts and deep dive
uv run python -m ftse_trading.models.final            # live models
uv run python scripts/daily_signals.py                # today's signals and the Telegram text
```

**Quick option for reviewers (about 7 minutes).** Run the download, `features.build`, `models.final` and
`scripts/daily_signals.py` only. This fits the random forest and tail model once and prints today's signals. It
skips the tuning, walk-forward and simulation steps.

**Timings.** A clean clone on a Windows laptop, following the steps above in order, with the full download:

| Step | Time |
|---|---|
| `uv sync` | 0.5 min |
| `uv run pytest` | 2 min |
| `data.local --download` | 4 min |
| `features.build` | 0.6 min |
| `data.members` | 0.1 min |
| `models.train` | 15.5 min |
| `risk.report` | 2.4 min |
| `models.walkforward` | 15.7 min |
| `simulation.run` and `deepdive` | 2.8 min |
| `models.final` | 1.8 min |
| `scripts/daily_signals.py` | 0.6 min |
| **Whole run** | **about 46 min** |

Running the simulation again from the saved parquet files took 3 minutes and gave an identical comparison table,
so the steps after the download are deterministic.

**Reproducing the published results.** The tables above come from a download on 7 Dec 2026. Free data changes,
so the repository pins what it can:

- `reference/ftse350_universe.csv` is the constituent list (257 companies, with sectors). A first download uses it
  by default. Add `--refresh-universe` to get today's list instead.
- `--end-date 2026-12-07` cuts the download at that day, so later prices and macro releases are left out.
- `reference/download_fingerprint.csv` holds row counts and checksums per ticker and macro series, with no
  values. `uv run python scripts/check_download.py` compares your download with it and lists what differs.

```
uv run python -m ftse_trading.data.local --download --end-date 2026-12-07
uv run python scripts/check_download.py
```

What I found when I compared downloads. A download from 11 Dec had the same 257 companies and the same 267
tickers as the one from 7 Dec, with 3 more trading days at the end. Raw prices, volumes and splits for 2005 to
2021 did not change. Dividend values changed for 33 tickers (350 rows in all, by under 1% each), and adjusted
closes shifted by less than 0.01% as a result. The latest days were restated too, mostly volume. Cut at 7 Dec,
the fingerprint check on the 11 Dec download finds nothing that needs a look. 20 of 274 tickers and series match
exactly, and 254 differ only in ways it labels as expected: restated dividends, restated latest days, two futures
series that Yahoo restates, and one extra day for markets that close after London.

I ran the whole chain three ways. The same files from 7 Dec, in a fresh clone, gave an identical comparison
table, so the code is deterministic. A fresh download cut at 4 Dec (the end date I used for the test, one day
earlier than the published run) did not give the same ranking.

- **The chosen strategy is robust to the revisions.** Validation Sharpe ratio 0.85 against 0.86, and test CAGR
  5.2% against 5.3%. The ten weakest strategies also kept their order.
- **The random forest strategies are not.** Revisions that moved adjusted closes by under 0.01% changed their
  ranks and their test results a lot. One rose from sixth to first on validation (Sharpe 0.66 to 0.88), and
  another fell from 9.8% to 0.0% test CAGR. Their spread, including the best test result, is mostly noise.
- Run on the pinned data, the validation rule would pick a different strategy from the one reported here. I kept
  the 7 Dec results as reported because that is when the choice was made, and I did not choose again after seeing
  the new ones. I did not isolate which revision causes the change.

A stability check like this, rerunning on slightly revised data, is a better way to choose a strategy than
validation rank alone.

**Databricks.** The same package runs as a bundle (`databricks.yml`, `resources/`). One job downloads the data,
runs the Lakeflow pipeline (bronze, silver and gold with expectations), checks the tables, builds the feature
tables and scores the latest date. See `AGENTS.md` for the commands.

## Automation and monitoring

- A daily job runs on weekdays after the London close. **The schedule is paused until one manual end-to-end run
  succeeds.** Databricks refused to start job runs on 10 and 11 Dec with "Triggering new runs for organization
  is currently disabled temporarily". This matches the Free Edition compute limit that other users report, but
  the message does not say so. The final score task and the dashboard have therefore **not run on Databricks**.
  Evidence that does exist: the earlier daily runs (download, pipeline, checks and features, 7 Dec), the
  schedule definition in `resources/daily_job.yml`, and the local scheduled mode (`scripts/daily_signals.py`),
  which runs the same package code.
- The signal sheet lists every stock every day with the return probability, the probability of a 10% fall, the
  expected loss, an action and a reason. It is published as `outputs/signal_history.csv`.
- Monitoring checks data freshness, out-of-sample quality over the last 12 months, tail calibration and feature
  drift. A dashboard definition shows the signals and the monitoring table. It has not been viewed with data.
- A Dockerfile runs the run-from-file mode. It builds (about 4 minutes) and a run with the data folder mounted
  scored the latest date in about 1 minute. Build with `docker build -t ftse-trading .`, then run
  `docker run --rm -v "$PWD/data:/app/data" -v "$PWD/outputs:/app/outputs" ftse-trading`.

## Future work

- Telegram message. The sender code is in `src/ftse_trading/monitoring/telegram.py`. It is untested against a
  real bot and no token is set.
- A regularised gradient boosting challenger, and a generalised Pareto severity model for the tail.

## Known limitations

- **Survivorship bias.** See the first result above. The January 2022 rerun cannot restore delisted companies.
- **Weak signal.** Rankings of strategies change between validation and test.
- **Turnover is high** (6 to 14 times a year for the random forest strategies, counting buys and sales), so
  costs matter.
- **Yahoo data quality.** Unit glitches and wrong adjusted closes for London dividends are handled in the
  pipeline, with quarantine tables. See `_docs/data-sources.md`.
- **Test results were seen** before the later design changes. Choices were made on validation only.
- Research only. Nothing here is investment advice.
