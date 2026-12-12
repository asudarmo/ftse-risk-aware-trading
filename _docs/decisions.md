# Decision log

Format: date, decision, why, alternatives considered. Newest at the bottom.

## 2026-12-03 Project choice
Decision: a FTSE 350 strategy with Bank of England rate features (idea A), plus an actuarial-style tail-risk
overlay (idea D).
Why: a non-US market and new macro sources earn rubric points cheaply. It is the lowest-risk option for 10
days. The rate and risk angle fits banks, insurers and asset managers.
Alternatives: hourly crypto lakehouse (weaker fit for financial-services employers), SEC EDGAR point-in-time
fundamentals (stronger data-engineering story but XBRL cleaning risk), tail-risk overlay on the course's US
universe (no new-market point).

## 2026-12-03 Product output and human role
Decision: each run publishes a signal sheet, a paper portfolio and monitoring tables. Runs are fully
automated. Paper trades are automatic. A person decides on any real trade, reviews monitoring and triggers
retraining.
Why: meets the course brief (predictions, strategy, simulation, automation) without placing real orders.
Alternatives: broker paper trading via API (no simple free option for LSE stocks within the deadline).

## 2026-12-03 No custom web app
Decision: Databricks AI/BI dashboard, a daily Telegram message, and static charts in the README.
Why: the deadline is short, the rubric gives one point for monitoring either way, and the Health Pricing
Workbench already shows custom app work.
Alternatives: Databricks App (Streamlit), kept as a stretch goal.

## 2026-12-03 Platform
Decision: Databricks Free Edition for the live mode, with a local snapshot mode for reviewers.
Why: shows Databricks skills at no cost. Peer reviewers may not have Databricks, so the same package must run
locally from a parquet snapshot.
Alternatives: Databricks 14-day trial (no egress limits, but expires before peer reviews end), local only.
Open: Free Edition restricts outbound internet to an unpublished allowlist. Gate 3 decides where each source
is downloaded.

## 2026-12-03 Process
Decision: reuse the Health Pricing process (AGENTS.md, decision gates, GitHub issues, lite QA, writing-style
test), with QA focused on look-ahead bias.
Why: it worked on two earlier projects and gives evidence of checking AI output.

## 2026-12-03 Incremental batch processing
Decision: the pipeline runs as incremental batch in triggered mode. Auto Loader picks up only new files in
bronze, silver merges on (ticker, date), and gold recomputes a trailing window for rolling features. Runs are
started by a schedule, or by new files arriving in the Volume if Free Edition supports file-arrival triggers
(checked in M1).
Why: prices are daily and macro data is monthly, so streaming adds nothing. Continuous mode would use up the
Free Edition compute allowance. Incremental loading meets the rubric's automation criterion.
Alternatives: full reload on each run (simpler but slower, and misses the incremental-loading point),
continuous streaming (no benefit for daily data).

## 2026-12-05 Point-in-time joins, feature store and run modes
Decision: gold features are Unity Catalog time series feature tables, with macro values keyed by publication
date and joined as-of. Targets sit in a separate table. Locally, the same join uses pandas `merge_asof`, with
a parity test. Three run modes (gold snapshot, silver snapshot, download), with snapshots published on
Hugging Face. Backtests use out-of-sample predictions only, walk-forward if time allows.
Why: look-ahead bias is the main risk to honest results. The feature store makes the as-of join and the
scoring lookups consistent. Reviewers cannot use the Free Edition workspace, so they need snapshots.
Alternatives: plain Delta tables with Python as-of joins everywhere (kept as the fallback if the feature
engineering client fails on Free Edition), giving reviewers workspace access (needs tokens and an account).
Open: exact periods at gate 2. Proposed train 2005–16, validation 2017–21, test 2022 onwards, 20-day gaps.

## 2026-12-05 Repository and dependencies
Decision: public repo `asudarmo/ftse-risk-aware-trading`. The user approved the runtime dependencies in
`pyproject.toml` and the dev tools jupyterlab and ipykernel. `databricks-feature-engineering` is installed only
in the Databricks job environment.
Why: the local path uses pandas, so it does not need the Databricks-only client.
Alternatives: approving the modelling packages later.

## 2026-12-05 Gilt yields from the yield-curve spreadsheets
Decision: use the 2-year and 10-year zero-coupon (spot) nominal yields from the Bank of England yield-curve
spreadsheets. Bank Rate and SONIA come from the database CSV endpoint.
Why: the database series found in M1 start at 5 years. Taking both maturities from one source keeps the 2s10s
slope consistent.
Alternatives: 5-year and 10-year par yields from the database (no 2-year, changes the planned slope).

## 2026-12-05 Databricks naming and code layout
Decision: schema `workspace.ftse` and Volume `/Volumes/workspace/ftse/landing/<source>/`, with catalog, schema
and Volume names as bundle variables. Jobs run scripts from the synced workspace files and import the package
from `src/`.
Why: the `workspace` catalog already exists, so no catalog or workspace setting is created. Installing the
package as a wheel would also force its version pins onto the serverless environment.
Alternatives: a new `ftse` catalog, building a wheel (revisit in M2).

## 2026-12-05 Free Edition feasibility results
Decision: keep the planned design. Feature store tables for the as-of join, TA-Lib for indicators, and
file-arrival triggers available if wanted.
Why: all checks passed on serverless compute (`_docs/data-sources.md`).
Alternatives: the fallbacks in the plan (plain Delta joins, a pure-Python indicator library) are not needed.

## 2026-12-06 Gate 1: stock universe and survivorship bias
Decision (user): today's FTSE 350 without investment funds, with the list saved with its download date. Real
estate investment trusts stay. In M6 the test period is run again using only January 2022 members, and the two
sets of results are reported side by side.
Why: investment funds are portfolios rather than operating companies, and the remaining rows still pass 1
million.
Limitations: survivorship bias (a) biases the tail-risk model towards fewer and smaller large losses, so actual
against expected will look better than it should, and (b) flatters comparisons with the FTSE All-Share, which
held companies that later failed and did not yet hold companies that were added later. The January 2022 rerun
removes later additions but cannot restore delisted companies that have no prices.
Alternatives: all of today's FTSE 350, point-in-time membership from Wikipedia history (full lists only from
late 2018).

## 2026-12-06 Gate 3: where sources are downloaded
Decision (user): all downloads run inside Databricks. One full backfill, then each daily run fetches the last 10
trading days and silver merges on (ticker, date). One job with the tasks download, pipeline and score (score is
added in M7). A file-arrival trigger is optional and not used. Local download mode and GitHub Actions are the
fallbacks.
Why: every source was reachable from serverless compute, and no Databricks token is needed in GitHub.
Alternatives: GitHub Actions for all sources or for yfinance only.

## 2026-12-06 Publication lags and inflation series
Decision (user): US series and US market tickers are lagged by one trading day. CPI (D7G7) replaces CPIH for the
whole period. Before 2016 the publication date is the end of the following month.
Why: US values appear after the London close, and CPIH before 2013 was calculated after the event.
Implementation: Brent, gold and GBPUSD are lagged in the same way, because their daily values also settle at or
after the London close. SONIA and gilt yields are published on the next business day, and Bank Rate on the same
day. From 2016, CPI uses the date of the first ONS release that contains the month.
Alternatives: no lag for FX and commodities (risks look-ahead).

## 2026-12-06 Yahoo terms and what is published
Finding: the Yahoo Terms of Service (last updated 1 November 2026) prohibit collecting data by automated means
without permission, and using their data to create a database or service that substitutes for theirs. They also
bar reuse for commercial purposes. This applies to downloading with yfinance, not only to publishing.
Decision (user's default): publish only the gold snapshot of features and forward returns, with no raw prices.
Reproducing silver uses the download mode. The project stays non-commercial research. yfinance is kept because
it is the course data source.
Consequence: the M2 gold price table holds prices, so it is exported for private use only. The publishable
snapshot is built from the M3 features.
Alternatives: publish prices (not acceptable), publish nothing (reviewers could not run the quick mode), use a
licensed data source (costs money).

## 2026-12-06 Universe detail: which companies count as investment funds
Decision: funds are removed by sector label, with a short override list in `data/universe.py`. Man Group is kept
although Wikipedia labels it an investment trust. Eight listed funds under general financial labels are removed
(3IN, GCP, INPP, PPET, SEQI, SOI, VEIL, VOF). The universe is 260 companies, not the 267 estimated at gate 1.
Sector labels are mapped to ICB supersectors.
Why: the labels are inconsistent, and the gate 1 decision is about funds rather than labels.
Alternatives: filtering on labels only (keeps eight funds and drops Man Group).

## 2026-12-06 Silver price rules
Decision: drop rows with no positive price. For stocks, drop leading placeholder rows (no volume and no price
range) and rows before a listing break (a rise of 20 times or more that is not a unit switch, or a 100 times move
across a gap of more than 60 days). Repair 100 times unit switches, using the latest stretch of at least 20 rows
as the correct unit. Every repaired or dropped row goes to `quarantine_prices`.
Why: real cases showed all three patterns. Zero volume alone also removed real WPP and IWG prices.
Known limit: a few daily moves above 50% remain. Most look like market events, but they have not all been
checked. A pipeline expectation counts them without dropping them.
Alternatives: the yfinance repair option (changes values without a log).

## 2026-12-06 Incremental load
Decision: each daily run fetches the last 10 trading days, or more after a gap. A ticker with a dividend or split
in that window has its full history fetched again. Silver keeps the most recently downloaded row per key.
Why: Yahoo restates past prices after a dividend or split, so merging only 10 days would leave a false jump in
adjusted prices.
Alternatives: computing adjustments ourselves, or a full reload every day.

## 2026-12-06 Monthly GDP not downloaded (to be confirmed)
Decision: M2 does not download monthly GDP, although the plan lists it.
Why: GDP is revised often, the plan already prefers rates and inflation, and no feature depends on it yet.
Status: this is a change of scope, so it needs the user's confirmation.

## 2026-12-06 Total return is rebuilt, not taken from Yahoo
Decision: gold `adj_close` and `return_1d` are built from the split-adjusted close plus the dividend.
`price_return_1d` is kept as well. A dividend over 10% of the previous close with no matching price fall is set
to zero.
Why: QA found that Yahoo's adjusted close applies about 1% of most London dividends, which understated returns.
Some dividend values are also implausible.
Alternatives: Yahoo's adjusted close (wrong), price returns only (ignores income, which matters for banks,
insurers and utilities).

## 2026-12-06 Further cleaning rules after QA
Decision: three more funds removed (UKW, SEIT, SYNC), so the universe is 257 companies. Opens, highs and lows
more than 5 times from the close are repaired. Runs of 5 or more stale placeholder prices are dropped. A listing
break must persist, so one bad tick cannot remove history. Weekend rows and unfinished US bars are not stored.
Why: each was found as a real case or a constructed failure during QA. Stale prices would understate risk.
Alternatives: leaving them to feature code.

## 2026-12-07 Monthly GDP dropped
Decision (user): monthly GDP is not used.
Why: it was first published in 2018, earlier months were calculated afterwards, and it is heavily revised, so a
backtest would see values that nobody had at the time.
Alternatives: quarterly GDP with release dates (more work for little signal).

## 2026-12-07 Stocks quoted in dollars and euros
Decision (user): CPG.L, IHG.L, BCG.L and MTLN.L are converted to sterling pence with daily GBPUSD and GBPEUR
from yfinance, using the last rate dated before the trading day. A stock whose quote currency changes within its
history would be dropped.
Check: none of the four shows a currency break (no jump of the size a change would cause), so all are kept.
Why the previous day: Yahoo's daily FX value matches the hourly value at about 00:00 London on its date, and a
live run never stores the current day's bar. Using the previous value gives the backtest and the live run the
same number, at the cost of a gap to the rate at the London close.
Alternatives: the same-day value (closer to the London close, but not stored by a live run that evening).

## 2026-12-07 Backtest availability equals live availability
Decision (user): US yields are lagged two trading days, and the same principle applies to every macro series.
Evidence: on Monday 7 Dec at 18:10 London, Bank Rate and gilt yields reached Friday, while SONIA and FRED yields
reached only Thursday.
Lags: Bank Rate and gilt yields one weekday, SONIA and US yields two weekdays, CPI on its release date, US and
global market tickers one weekday. Stock and UK index prices are same day. This assumes the daily job runs after
17:00 London.
Limit: the lags rest on one observation and the publishers' usual practice. Holidays can delay a release by a
further day.

## 2026-12-07 Gate 2 inputs: like-for-like comparisons
Decision (user): the target is the stock price return minus the FTSE All-Share price return. Simulations compare
total returns with a total-return benchmark. A total-return strategy is never compared with the price index.
Benchmark: FTAL.L, the State Street SPDR FTSE UK All Share UCITS ETF (accumulating, in pounds, from February
2012). It returns more than the price index, as dividends would suggest. It covers all
out-of-sample years. Its returns are net of fund fees.
Still open at gate 2: horizon, threshold and the periods.
Alternatives: the price index plus an assumed dividend yield (not needed).

## 2026-12-07 No publication of Yahoo-derived data
Decision (user): keep yfinance with incremental 10-day downloads for this non-commercial project. Publish no
Yahoo-derived data (raw prices, returns or features). The run-from-file regime saves the user's own download to
local parquet and reads it later. Only results are published (metrics, charts, signal history). No Hugging Face
token is needed for now. This replaces the earlier plan to publish snapshots.

## 2026-12-07 Feature design
Decision: features are returns, ratios and ranks, never price levels. A price series is split at gaps of more
than 10 days, so no window runs across missing history. Macro values are joined as of their publication date.
Why: the adjusted close is rebased by each new dividend, and dropped stale prices leave gaps.
Alternatives: use adjusted price levels (values would change after the prediction date).

## 2026-12-07 Target calendar and stale prices
Decision: the 20 days are FTSE All-Share trading days. A stock with no price in the 5 days up to the end date
has no label. Labels are stored in their own table, apart from the features.
Why: every stock is then measured over the same window as the benchmark, and a label cannot leak into the
features.
Alternatives: count each stock's own rows (windows would differ between stocks). The horizon, threshold and
periods are still open at gate 2.

## 2026-12-07 Fixes from the M3 QA review
Decision: features reinvest dividends forwards from each stock's first row, and prices are rounded, so later
dividends and splits cannot change earlier values. There is no label on a day without a FTSE All-Share level.
The daily download checks quote currencies on Mondays and stops if one has changed. The feature tables are
merged in full and rows that left gold are deleted.
Why: QA showed that anchoring on the latest close changed up to 75 feature columns through rounding.
Alternatives: check currencies on every run (257 extra requests a day). Merge only recent rows (older repairs
would not reach the tables).

## 2026-12-08 Gate 2: horizon, label and periods
Decision (user): 20 trading days. The label is 1 if the stock price return minus the FTSE All-Share price return
is above zero. Train January 2005 to December 2016, validation February 2017 to December 2021, test from
February 2022, with gaps of 20 trading days. Trading costs are handled by the decision-rule threshold, tuned on
validation.
Also decided:
(a) Labels overlap, so the effective sample is the number of separate 20-day windows (151 in train). Tuning folds
use the same 20-day gaps, and small differences in metrics are treated as noise.
(b) The share of positive labels differs by period (52.4% train, 51.6% validation, 47.9% test), so precision is
always compared with the base rate of its own period.
Alternatives: a label of more than 2 points above the index (fewer positives, and the margin is a judgement
call). A test period from February 2020 (leaves only about three years for validation).

## 2026-12-08 Yahoo values in public places
Decision (user): no Yahoo price or return values in issues, comments, commits or documents. Use row counts,
shares, tickers and dates only. QA comments that quoted values were deleted and posted again without them. Git
history is not rewritten.

## 2026-12-08 Model comparison design (set before any model was run)
Decision: hyperparameters come from expanding-window folds inside train (checked years 2012 to 2016). A training
row is used only if its label ends before the checked period starts. Models are fitted on every fifth trading
date and judged on every date. Each model is fitted once on the train period and predicts validation and test.
Selection rule: the recommendation uses validation only. The main measure is the average daily AUC (how well
the model ranks stocks on the same day). If the gap to a simpler model is within resampling noise, the simpler
model is preferred.
Costs for the decision threshold: 0.5% stamp duty plus 0.1% a side for spread and commission, 0.7% a round trip.
Why: neighbouring days share most of their 20-day label, so every fifth date loses little and runs five times
faster. Fixing the rule first stops the test period from steering the choice.
Alternatives: folds that run into the validation years (validation would no longer be unseen when the threshold
is chosen). Fitting on every date (slower, little extra information).

## 2026-12-08 Decision threshold rule, corrected after QA
Decision: the threshold is the one whose validation picks gain most in total after costs. Candidates keep the
top 1%, 2%, 5%, 10%, 20% or 30% of rows and must pick something on at least a fifth of days. A candidate that tied
probabilities widen to more than 31% of rows is skipped. If none gains, the rule picks nothing.
Why: the first version compared average gains, so the cost cancelled out and had no effect, against the gate 2
decision. The change was made after the test results had been seen. It uses validation only and does not touch
the daily AUC used to choose the model.
Alternatives: the best average gain with a pick-nothing option (favours very few picks, which a few large moves
can decide).


## 2026-12-09 Gate 4: return model
Decision (user, applying the preset rule): a paired block bootstrap of the daily AUC difference on validation only
(blocks of 20 trading days). Random forest minus one-signal baseline 0.0144 (interval -0.0015 to 0.0298). Logistic
minus one-signal 0.0103 (-0.0016 to 0.0225). Random forest minus logistic 0.0041 (-0.0104 to 0.0187). Every
interval includes zero, so no model clearly beats the one-signal baseline and the simpler model is chosen:
**B, the one-signal baseline (relative 20-day return within the sector)**.
Why logistic regression (A) was not chosen: its test interval includes 0.5 and its test log loss is worse than
the base rate, so its probabilities are overconfident. Overriding the preset rule after seeing test results
would also let the test period steer the choice.
Two predictions go into M6: the gate 4 choice for threshold strategies, and the random forest (the course model)
for top-k strategies, which use ranks and need no threshold.
Diagnostic (time-boxed, `outputs/model_diagnostics.csv`): mean daily AUC on training / tuning folds / validation /
test. One-signal .513 / n.a. / .509 / .509. Logistic .547 / .524 / .519 / .504. Random forest .614 / .522 /
.523 / .512. XGBoost .674 / .529 / .520 / .500. XGBoost without macro .655 / .532 / .516 / .504. A heavily
regularised XGBoost (depth 3, 1,200 trees at learning rate 0.01, tuned on the folds only) .596 / .526 / .518 /
.509. Training AUC far above validation shows overfitting to the training era. Regularising narrowed the gap and
changed no conclusion. Further XGBoost work is optional and parked (user, 9 Dec).
Findings for the README: Bank of England features did not improve the return model (XGBoost with and without
macro). XGBoost looked best in the tuning folds and worst on test, a sign of overfitting to the training era
with a weak signal. The macro features are tested again in the M5 tail-risk model.
Tuning check: each fold fits the whole pipeline (clip limits, imputer, scaler, model) on that fold's training
rows only, because `tune` builds a fresh pipeline for every fit.

## 2026-12-09 Publication rule and outside comments
Decision (user): allowed are aggregated results (CAGR, Sharpe ratio, maximum drawdown, hit rate, precision,
turnover), growth charts of strategy and benchmark, summary tables by year, sector or regime, and signal history
(date, ticker, probability, action). Not allowed are files of daily prices or returns for any security or index,
benchmark daily values as data, feature tables, and realised returns per stock in the signal history.
Only comments by asudarmo are input. A comment on #13 from another account (an advert) is ignored.

## 2026-12-09 Planned changes for M6 (test results had been seen)
Decision (user): these changes were chosen after the test results of M4 were viewed. Every variant is chosen on
validation only, and the README says so.
1. Daily cross-sectional percentile ranks of the stock features (rank within each date), next to the raw ones.
2. Macro levels replaced by 3 and 6 month changes and the position within the trailing 3-year range.
3. Walk-forward backtest: refit yearly on data up to that year (label end before the test start) and predict the
   next year. Expanding and 8-year rolling windows are compared on validation years only.
4. Low turnover: rebalance every 20 days, sell only when a stock falls well out of the top group, at most 5
   positions, because a round trip costs 0.7%.
5. The fixed model is reported as the baseline next to walk-forward.

## 2026-12-09 Gate 5: tail-risk definition
Decision (user): option A with refinements.
1. The loss is measured on the dividend-adjusted close (the rebuilt series), so an ex-dividend drop is not a loss.
   Target column `fwd_min_total_return_20d`: the worst close in the next 20 trading days against today's.
2. Event: the worst close is at least 10% below today's. Severity: gamma GLM for the excess beyond 10%, with
   losses capped at 100%. Expected loss without a stop = P(event) x (10% + expected excess). Described in the
   README as an excess-of-loss layer above a 10% deductible. A generalised Pareto severity is a README extension
   and is not built.
3. The stop-loss sits at the event threshold (-10% on the adjusted close). The frequency model is then the
   probability of hitting the stop within 20 days, and the severity model measures the loss the stop avoids.
   Stops trigger on closes only, never on intraday highs or lows, sell at the next close and pay the 0.7%
   round-trip cost.
4. The frequency model is reported two ways: calibration (actual against expected by decile, year and sector,
   with and without macro features) and daily AUC.
5. If test A/E is off overall but ranking holds, the walk-forward refit may recalibrate the intercept on the
   latest year. Overall A/E is reported by period, with and without that shift.
Sizing: weight scaled down as expected loss rises, with a cap, and an avoid rule for the top decile of expected
loss. Settings are chosen on validation only (in M6, where the strategy runs). If time runs short, use a fixed
severity assumption (cut order in the plan).
Design choices: logistic regression is the frequency GLM (penalty chosen by mean log loss over the training
folds). The GBM challenger is optional and parked with XGBoost. Severity penalty is chosen by mean gamma
deviance over the same folds. Both use the same fitting rows (every fifth date) as the return models.

## 2026-12-09 Tail-risk model: without macro features
Decision: the tail-risk model for M6 uses the version without Bank of England and market features. Chosen on
validation only. Log loss 0.385 against 0.395 with macro (base rate 0.408). Frequency A/E 0.93 against 1.41
(macro under-predicts events). Daily AUC is the same within noise (0.695 and 0.699). Loss A/E is 0.99 on
validation and 1.03 on test. On test, frequency A/E is 1.07 and the loss A/E is 1.03, so the intercept shift is
not used (A/E 1.06 after it, and 0.93 to 0.99 on validation). The riskiest decile is over-predicted (A/E 0.79 on validation, 0.92 on test).
Penalties sit at the low end of their grids (C 0.0001, alpha 1), so the models are heavily regularised.
Why: the macro features did not help the tail model either, which matches the return model result.
Alternatives: with macro plus an intercept shift on the latest year (A/E 0.97 on test and 1.00 on validation after the shift, but 1.14 and 1.41 before it).

## 2026-12-09 Tail-risk baseline and macro retest (M6, chosen on validation)
Decision: the tail-risk model stays without macro features. The full frequency model is compared with one-feature
logistic models on 20-day and 60-day realised volatility (`outputs/tail_risk_summary.csv`).
Validation daily AUC: full model 0.695, volatility 20 days 0.650, volatility 60 days 0.682. The full model adds
0.046 over the 20-day measure (interval 0.037 to 0.055) and 0.013 over the 60-day measure (0.007 to 0.020). Log
loss 0.386 against 0.397 for both. Test: adds 0.039 and 0.020. So most of the ranking comes from volatility, and
the other features add a small, steady amount.
Macro retest with the 3 and 6 month changes and 3-year range position (replacing the levels): validation daily AUC
gain over the version without macro 0.004 (interval 0.003 to 0.006), log loss 0.385 against 0.386, A/E 0.91 against
0.93. That is not a clear gain, so the no-macro version stays. Penalties were not retuned (fixed at the M5 values),
and the training rows use every fifth date of the whole calendar, so the numbers differ slightly from M5.
Test A/E of 1.07 means slightly more large losses than expected, which is consistent with survivorship bias.

## 2026-12-09 M6 variants and walk-forward (chosen on validation only)
Decision: keep the raw features and an expanding window. Random forest validation daily AUC (fitted once on train):
raw 0.523, ranks 0.523 (gain -0.001, interval -0.010 to 0.009), ranks with macro changes 0.517 (gain -0.006,
interval -0.024 to 0.010). Expanding against 8-year rolling windows (refit yearly, validation years): 0.524 against
0.518 (rolling minus expanding -0.006, interval -0.013 to 0.001). No variant clearly beat raw and rolling did not
beat expanding, so the simpler options stay. Test results had been seen in M4 before these variants were added.
The random forest keeps the M4 settings (depth 5, leaf 200) and the tail model keeps the M5 penalties, so
nothing was retuned per variant.

## 2026-12-09 M6 strategies and simulation design
Decision: day-by-day simulation of closes (dividend-adjusted, so dividends are reinvested). Signals at a close are
traded at the next close. A purchase costs 0.6% (0.5% stamp duty plus 0.1%), a sale 0.1%. At most 5 positions,
decisions every 20 trading days, a holding is sold only when its rank falls below a hold rank (5, 10, 20 or 40,
chosen on validation). Stops look at closes only (10% below the purchase close) and sell at the next close.
Cash earns nothing. The benchmark is the total-return tracker FTAL.L.
- sim1: top 5 by the return model, equal weights.
- sim2: sim1 with a probability threshold, chosen on validation by the gate 2 rule (it can pick nothing).
- sim3: sim1 with the stop, no stock in the daily top decile of expected loss, and weight = 20% while expected
  loss is at most a target (1%, 2% or 4%, chosen on validation), then falling in proportion.
- sim4: sim3 that cuts new positions to 0% or 50% of the normal size while Bank Rate is rising (chosen on validation).
Each strategy runs for the one-signal baseline and the random forest, fixed and walk-forward. Settings are chosen by
validation Sharpe ratio (no risk-free rate). The best strategy on validation is reported on test.
Survivorship rerun: January 2022 members come from the Wikipedia revisions of the FTSE 100 and FTSE 250 pages on 31
Jan 2022 (350 members). 196 are in our data. Delisted members have no prices and cannot be added back.
Known limits: the stop and the avoid rule use the tail model fitted without macro features. Hold ranks are
limited to 5 to 40. Turnover stays high (6 to 24 times a year, buys and sells counted) because the signals change
each month.

## 2026-12-09 M6 results (validation choice, test report)
Best on validation by Sharpe ratio: random forest, walk-forward, sim4. Validation CAGR 6.6%, Sharpe 0.85, maximum
drawdown -11.7%, invested 40% of days. Benchmark FTAL.L: CAGR 5.2%, Sharpe 0.39, maximum drawdown -35.3%.
Test: strategy CAGR 5.2%, Sharpe 0.63, maximum drawdown -10.8%, invested 37%. Benchmark CAGR 10.7%, Sharpe 0.87,
maximum drawdown -13.2%. January 2022 members only: strategy CAGR 0.1%, Sharpe 0.05. The strategy kept a smaller
drawdown but lagged the benchmark on test. Test CAGR falls with January 2022 members only for 12 of 16 strategies.

## 2026-12-10 Gate 6: the chosen strategy and its benchmark
Decision (user): option A. The validation winner (random forest, walk-forward, sim4) is the chosen strategy,
reported plainly: smaller drawdown than FTAL.L but a lower CAGR and a lower Sharpe ratio on test. The README does
not claim the exceptional-profitability point. It shows one table of all 16 strategies (validation rank, test
CAGR, Sharpe ratio and maximum drawdown, chosen strategy marked) and notes that the best test strategy ranked fifth
on validation, so rankings are unstable with a signal this weak.
README headline: on January 2022 members only (196 of 350 with prices), the chosen strategy's test CAGR falls to
about zero and 12 of 16 strategies fall, so most of the apparent return came from survivorship bias. The benchmark
is not affected. The true effect may be larger.
Checks: (1) average exposure of the chosen strategy is 40% on validation and 37% on test. FTAL.L at the same
exposure (rest in cash) has a test CAGR of 4.0%, Sharpe ratio 0.87 and maximum drawdown -5.0%. On validation the
strategy beat it on all three. (2) The January 2022 rerun uses only tickers in the gate 1 universe (no fund
tickers), so funds are excluded like the main run. Of the 154 members without prices, 54 are funds on today's pages
and 100 are no longer in the indices. So the missing companies that matter are about 100, not 154.

## 2026-12-10 M7 automation and monitoring design
Decision: live scoring uses the gate 6 strategy (random forest, sim4) with the validation settings saved in
`outputs/simulation_results.csv`. A person fits the live models (`ftse_trading.models.final`, about once a year,
like the walk-forward refits) on rows whose labels ended before the latest date. The daily run scores the latest
date, appends the scores to a history, and replays the exact simulation over that history from the first scored
date, with positions left open. The orders the replay leaves at the last close are the day's signals. So the paper
portfolio follows the same rules and costs as the backtest, with no second copy of the logic.
Go-live is the first scored date (7 Dec 2026). Past days are not backfilled, because a model fitted through today
would score them in sample.
The Databricks daily job gets a `score` task after the features task and a weekday schedule at 18:30 London time
(unpaused). The task needs scikit-learn 1.9.1 (the version that pickled the model) and reads the model from the
Volume. Monitoring covers freshness, out-of-sample quality over the last 12 months of walk-forward predictions
(daily AUC, top-5 hit rate, tail A/E), and drift (PSI of five features against the training sample, warning at
0.25). The quality and drift checks run in the run-from-file script (`scripts/daily_signals.py`). The Databricks
`monitoring` table holds freshness, the rate regime and the model date only. The dashboard reads the `signals` and `monitoring` tables. The Telegram message is built and tested but
sends only when `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are set, because creating a bot is the user's step.
Known limits: on 10 Dec Databricks refused to start any job run ("triggering new runs is currently disabled
temporarily"), so the score task and the dashboard have not run on Databricks yet. The first signals on 7 Dec are
empty, because Bank Rate is in a rising regime and the strategy then buys nothing.

## 2026-12-11 M7 stays open until verified
Decision (user): M7 is not accepted until one manual end-to-end Databricks run succeeds. The weekday schedule is
paused (`pause_status: PAUSED`) and is unpaused only after that run. The run also serves as the QA re-check of the
missing yfinance fix (#23). Test runs are kept to a minimum.
The exact refusal on 10 Dec, from `databricks bundle run daily` and `bundle run hello`: "Error: cannot start job:
Triggering new runs for organization <id> is currently disabled temporarily." The message does not name a cause.
It may be the Free Edition compute allowance, so the first manual run is retried the next morning.
The signal sheet lists every stock every day, with the return probability, the probability of a 10% fall, the
expected loss, an action (BUY, SELL, HOLD or NONE) and a reason (for example "no buy: rate filter"). Telegram
is not set up: no token is in `.env`, nothing is copied to a Databricks secret scope, and the dashboard covers
monitoring.

## 2026-12-11 Pinned reproduction

Decision: a first download uses the committed constituent list in `reference/` by default. `--end-date` cuts the
download at a fixed day (2026-12-07, the last day of the published run). `reference/download_fingerprint.csv` holds row counts
and checksums with no values, and `scripts/check_download.py` compares a reviewer's download with it. No snapshot
of Yahoo data is published.

Why: a fresh download on 11 Dec ranked the strategies differently on validation. The universe and tickers were
the same, raw prices for 2005 to 2021 were identical, and dividends for 33 tickers had been revised. The same
files in a fresh clone gave an identical table, so the code is deterministic. A pinned run cut at 4 Dec did not
reproduce the ranking either. The README says so and keeps the 7 Dec results as reported.

Alternatives: a frozen snapshot of the data (not allowed by the publication rule), a fixed date for the daily
job (not needed, it appends).

Update (12 Dec, user): the default end date is 7 Dec so it matches the published run, and the fingerprint was
regenerated. The test run used 4 Dec, one day earlier. The compare script labels expected revisions apart from
missing tickers and row gaps.
