# FTSE 350 Strategy with Rate Regimes and a Tail-Risk Overlay, Project Plan

Capstone for the DataTalksClub Stock Market Analytics Zoomcamp 2026 (project attempt 2, due 13 Dec 2026,
23:59 Dublin time, peer reviews due 21 Dec 2026). It is also a portfolio project for data engineering and
data science roles in financial services. Working title. The repo name is to be confirmed in M1.

This plan is the source of truth for scope. Status: draft, 3 Dec 2026, updated 7 Dec 2026.

## 1. Why this project

Audience: course peer reviewers, and hiring managers for data roles at banks, insurers and asset managers.

| Skill a financial-services employer looks for | Project component |
|---|---|
| Building reliable data pipelines on a lakehouse | Databricks medallion pipeline (bronze, silver, gold) with data-quality expectations and incremental loads |
| Point-in-time correct financial data | Macro data joined on its publication date, not its reference date · no look-ahead in features or targets |
| Predictive modelling with honest validation | Time-based train, validation and test periods · walk-forward checks · several models compared |
| Risk modelling | Actuarial-style frequency and severity model of large losses, used to size positions |
| Production habits | Scheduled jobs, MLflow tracking, tests, CI, monitoring, documented decisions |
| Clear communication | README, notebooks that explain each step, dashboard |

## 2. Problem and product

### 2.1 Problem

A UK equity investor wants to know, after each London close, which FTSE 350 stocks are likely to beat the
FTSE All-Share over the next 20 trading days, and which of them carry a high risk of a large loss over the
same period. UK interest rates moved sharply in 2022–23, and banks, insurers and property companies react to
rates in different ways. So the project tests whether Bank of England rate and gilt-curve features add value
to the price-based features taught in the course.

This differs from the course setup (190 large US stocks, 30-day horizon) in market, exchange, benchmark,
macro data and the added risk model.

### 2.2 What the product outputs

Each scheduled run produces three things.

1. **Signal sheet** (one row per stock per day): probability of beating the FTSE All-Share over 20 trading
   days, probability of a large loss, expected loss, recommended action (buy, hold, sell or avoid), target
   portfolio weight, and short reason codes.
2. **Paper portfolio**: the best strategy's trades are executed on paper by the system. It keeps positions,
   cash, the equity curve and performance against the benchmark.
3. **Monitoring**: hit rate and calibration of predictions whose 20-day window has closed, data freshness,
   and feature drift.

It is a research and decision-support tool. It is not investment advice and places no real orders.

### 2.3 Human input

- At run time the system is fully automated, from download to published signals and paper trades.
- A person decides whether to act on the signals with real money, reviews the monitoring, and approves model
  changes. Retraining is triggered by a person, not automatically.
- At build time, the decision gates in `AGENTS.md` need the user's approval.

### 2.4 Interface

No custom web app. The outputs are shown in three ways.

- A Databricks AI/BI dashboard (signals, paper portfolio, monitoring)
- A daily Telegram message with the new trades (bonus point for monitoring)
- Static charts and tables in the README and notebooks, so reviewers without Databricks can follow

Why: the deadline is 10 days away, the rubric gives the same point for a dashboard or a bot, and the Health
Pricing Workbench already shows custom app work. A Databricks App (Streamlit) is a stretch goal only.

## 3. Data

| Source | Content | Frequency | Rubric role |
|---|---|---|---|
| yfinance | Daily OHLCV for FTSE 350 constituents · FTSE 100, FTSE 250 and FTSE All-Share indices · the course's market tickers (S&P 500, VIX, Brent, gold, GBPUSD) | Daily | Course data source |
| FRED | Course macro series (US rates, inflation) | Daily to monthly | Course data source |
| Bank of England database | Bank Rate, SONIA, nominal gilt yields (2-year, 10-year) | Daily | New data source |
| ONS | CPI inflation (D7G7) | Monthly, with publication dates | New data source |
| Constituent list | FTSE 350 members with ICB sector | Snapshot | Universe (source decided at gate 1) |

Size: about 350 stocks × about 20 years × 252 trading days is roughly 1.7 million stock-days, which meets
the 1 million record criterion.

Known data issues to handle and document:

- Survivorship bias, because today's constituents are used for past years (gate 1)
- LSE prices quoted in pence (GBp) with occasional 100× unit glitches, checked in silver
- ONS and BoE release lags, so macro values are joined on the date they became public
- Missing days and corporate actions (use adjusted prices for returns)

## 4. Method

### 4.1 Target and periods

- Main target: the stock's forward 20-trading-day price return minus the FTSE All-Share price return, as a
  binary flag (above zero or not). Price is compared with price (decided at gate 2).
- Simulations compare total returns with a total-return benchmark, the accumulating All-Share tracker FTAL.L.
  A total-return strategy is never compared with the price index.
- Each row is a decision point (ticker, date). Features use only what was known at that day's close. The
  label is known 20 trading days later.

Periods (decided at gate 2):

| Set | Dates | Purpose |
|---|---|---|
| Lookback | 2004 | Warm-up for rolling features only. No rows used for modelling |
| Train | Jan 2005 to Dec 2016 | Fit models. Includes the 2007–09 rate cuts, the financial crisis and the low-rate years |
| Gap | 20 trading days | Dropped, so training labels do not use validation-period prices |
| Validation | Feb 2017 to Dec 2021 | Choose models, hyperparameters, thresholds and strategy settings. Includes the Brexit vote aftermath and COVID |
| Gap | 20 trading days | Dropped |
| Test | Feb 2022 to the last labelled date | Used once, for the reported results. Includes the 2022–23 rate rises and the gilt crisis |
| Pending | Last 20 trading days | Features but no labels yet. Scored daily for the paper portfolio, then used for monitoring |
| Prediction | Latest close | Today's signal sheet |

- Tuning uses expanding-window folds inside train and validation (train to year N, check year N+1), with the
  same 20-trading-day gap before each checked year. The test period is not touched until the final evaluation.
- Labels overlap, so the effective sample is the number of separate 20-day windows (151 in train). Small
  differences in metrics are treated as noise.
- The share of positive labels differs by period, so precision is always compared with that period's base rate.
- Trading costs are handled by the decision-rule threshold, tuned on validation.
- Strategies are chosen on validation and reported on test, so picking the best of four does not flatter the
  test result.
- Known limitation: Bank Rate barely moved from 2009 to 2021, so rate features have little variation to learn
  from except 2005–09. The walk-forward backtest (4.5) lets later models learn from the 2022 rises.

### 4.1.1 Point-in-time (as-of) joins

- Macro and market tables carry the date each value became public (`published_date`), not only the period it
  describes. Each (ticker, date) row takes the latest value published on or before that date.
- On Databricks the as-of join is done by the Unity Catalog feature store (time series feature tables and
  `create_training_set`). Locally it is pandas `merge_asof`. A parity test checks both give the same training
  set on a sample, and a test pins down same-day publications (ONS publishes at 07:00, so that value is known
  at that day's close).
- Revisions: sources are downloaded as they are today, not as first published. This small leak is documented.
  Rates and inflation are rarely revised. Monthly GDP is not used.
- Availability in the backtest equals availability in a live run (`_docs/data-sources.md` lists each lag).
- Targets are kept in their own table, outside the feature tables, so a label cannot become a feature.

### 4.2 Features

- Course features: momentum and volatility indicators from TA-Lib, candlestick patterns, growth over several
  windows, macro from yfinance and FRED, date dummies.
- New features (20+, each described in `_docs/data-dictionary.md`): Bank Rate level and change, SONIA, gilt
  2s10s slope, real rate (gilt yield minus CPI), rate-regime dummies, sector dummies, sector × rate-change
  interactions, distance from the 52-week high and low, strength against the sector and the index, rolling
  beta, drawdown so far, volume shocks.

### 4.3 Return models

- From the lectures: DecisionTree and RandomForest
- New: XGBoost or LightGBM, and a logistic regression baseline
- Tuning with time-series cross-validation, tracked in MLflow
- Decision rules that keep only high-probability predictions

### 4.4 Tail-risk overlay (the actuarial view)

- Frequency: probability that the stock's drawdown over the next 20 trading days is worse than a threshold
  (for example 10%). Binomial GLM with a GBM challenger.
- Severity: size of the loss given that it happens. Gamma GLM, or a generalised Pareto fit for the tail.
- Expected loss = frequency × severity. It scales position sizes down, sets an avoid rule and sets the
  stop-loss level.
- Checks: calibration by decile, and actual against expected losses by sector and period.

### 4.5 Strategies and simulation

- sim1: vectorised, buy the top k stocks by probability
- sim2: probability threshold rule
- sim3: risk-aware, sizing by expected loss, stop-loss, at most 5 open positions
- sim4: rate-regime filter or long-short against the index (new strategy)
- Exact day-by-day simulation of the best strategy, reinvesting gains
- Backtest data: only out-of-sample predictions joined with realised returns. Never in-sample predictions.
  - Minimum: one fixed model trained on the train period, predicting validation and test.
  - Target: walk-forward, retraining once a year on all data up to that point and predicting the next year,
    giving a backtest from 2017 to the latest labelled date that matches how the live system retrains.
- Costs: 0.5% UK stamp duty on purchases, plus a spread and commission assumption
- Measures: CAGR, Sharpe ratio, maximum drawdown and rolling returns against the FTSE All-Share
- Deep dive: precision and returns by sector, rate regime, year and month, with examples of wrong predictions

## 5. Architecture

Two run regimes share one Python package (`src/ftse_trading/`), as the rubric asks.

| Regime | Starts from | Runs | For |
|---|---|---|---|
| Download | Live sources | The full pipeline, locally or on Databricks. The download is saved to local parquet | First run, daily runs and the latest data |
| Run from file | The user's own saved parquet | Features, as-of joins, models, prediction and simulation, with no download | Repeating or reviewing the work |

- No Yahoo-derived data is published (raw prices, returns or features). Only results are published: metrics,
  charts and signal history. A reviewer creates their own files with one download.
- Production use would need a licensed data vendor.
- Feature calculations are pandas functions in the package. On Databricks they run per stock with
  `applyInPandas`, and locally they run directly. Only the final as-of assembly differs (4.1.1).

Live flow:

1. Ingest. Download prices and macro data into a Unity Catalog Volume. Databricks Free Edition limits
   outbound internet to an unpublished allowlist, so if a source is blocked, a GitHub Actions cron job
   downloads it and uploads it to the Volume instead (decided at gate 3).
2. Lakeflow declarative pipeline, run as incremental batch in triggered mode (not continuous streaming,
   because the data is daily and monthly).
   - Bronze: Auto Loader reads only new files from the Volume into a streaming table, then stops.
   - Silver: cleaned and validated with expectations. New rows are merged on (ticker, date), so revised or
     re-downloaded days replace old values without duplicates.
   - Gold: Unity Catalog feature tables (per-stock daily features keyed by ticker and date, macro and market
     features keyed by publication date) and a separate targets table. Features are recomputed over the full
     history, so repairs to old prices reach the tables.
3. Training job. Builds the training set with as-of joins, tracks models in MLflow and registers them in
   Unity Catalog with their feature lookups. Run by a person.
4. Daily job. Score the latest data (feature lookups packaged with the model), update the paper portfolio, write signals and monitoring tables, send
   the Telegram message.
5. AI/BI dashboard on the gold tables.

Jobs and the pipeline are defined as code with Databricks Asset Bundles (`databricks.yml`, `resources/`).

## 6. Milestones

| Milestone | Dates | Deliverables | Done when |
|---|---|---|---|
| M1 Setup and feasibility | 5 Dec | Repo, uv, pytest, ruff, CI · Free Edition workspace · test which sources are reachable from serverless compute · TA-Lib install test · constituent list | Gates 1 and 3 decided · a hello-world bundle job runs |
| M2 Data pipeline | 6 Dec | Download scripts for all sources · bronze, silver and gold · expectations · incremental load · parquet files for the run-from-file regime | Row counts and checks pass · gold table over 1 million rows |
| M3 Features and EDA | 7 Dec | Feature sets (TO_PREDICT, NUMERIC, DUMMIES) · feature tables and targets table · as-of training set with parity test · 20+ new features documented · EDA notebook | Data dictionary complete · gate 2 decided |
| M4 Return models | 8 Dec | Baselines, DecisionTree, RandomForest, XGBoost or LightGBM · tuning · decision rules · MLflow | Comparison table on validation and test periods · gate 4 decided |
| M5 Tail-risk overlay | 9 Dec | Frequency and severity models · expected loss · calibration checks | Gate 5 decided |
| M6 Simulation | 10 Dec | sim1–sim4 · out-of-sample backtest (fixed model, walk-forward if time allows) · exact simulation with reinvestment and costs · benchmark metrics · deep dive | Gate 6 decided |
| M7 Automation and monitoring | 11 Dec | Scheduled daily job · two run regimes · workflow notebook · dashboard · Telegram message · Dockerfile | A clean scheduled run produces the latest signals |
| M8 Write-up | 12 Dec | README · notebooks run top to bottom · reproducibility check from a clean clone | A reviewer can follow and reproduce |
| Submit | 13 Dec | Buffer, final checks, submission | Submitted |

Work pauses at the end of each milestone for the user's review.

## 7. Rubric mapping

| Criterion | How the project meets it |
|---|---|
| Problem description (4) | UK market, 20-day horizon against the index, product definition, steps and findings in the README |
| Data sources (4) | Course sources and features · 20+ new features · BoE and ONS · about 1.7 million rows |
| Transformations and EDA (3) | One gold table with feature sets · rate, sector and risk features · EDA |
| Modelling (5) | DecisionTree, RandomForest, XGBoost or LightGBM, logistic regression · tuning · decision rules |
| Simulation (8) | Four strategies · exact simulation · CAGR, Sharpe ratio, drawdown · risk management · new strategy · deep dive. Beating the benchmark is not guaranteed and is reported honestly |
| Automation (5) | Scripts and a workflow notebook · uv dependencies · scheduled job · two run modes · incremental loading |
| Bonus (7) | Modular code · dashboard and Telegram · Dockerfile · cloud deployment on Databricks. Broker API is out of scope |

Target: about 30 of 36 points, depending on the profitability point and peer reviewers.

## 8. Cut order and risks

If time runs short, cut in this order:

1. Databricks App and any stretch goals
2. Telegram message (keep the dashboard)
3. sim4 (keep sim1 to sim3)
4. Severity model (keep the frequency model and a fixed severity assumption)

Never cut: point-in-time joins, time-based validation, the exact simulation with costs, the run-from-file regime
and the README.

Risks:

- A data source is blocked from Free Edition. Mitigation: GitHub Actions ingest into the Volume.
- The Free Edition compute quota runs out. Mitigation: daily schedule only, small SQL warehouse, local
  run-from-file regime for heavy research.
- TA-Lib does not install on serverless compute. Mitigation: a pure-Python indicator library, logged as a
  decision.
- yfinance changes or rate-limits. Mitigation: retries and the saved parquet files.
- Results look too good. Mitigation: QA pass on simulation code to look for look-ahead bias.

## 9. Out of scope

- Real orders through any broker (no broker API bonus)
- Intraday data, options and other asset classes
- A custom web app (stretch only)
- Investment advice

## 9. Updates after M4 (9 Dec)

- Gate 4 decided: the one-signal baseline for threshold strategies and the random forest for top-k strategies.
- M6 changes (rank features, macro changes, walk-forward, low-turnover rules): see `_docs/decisions.md`.
- Optional, parked: more XGBoost tuning, only if time remains after M8 drafts.
