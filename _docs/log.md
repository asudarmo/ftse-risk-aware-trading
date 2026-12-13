# Session log

Newest at the bottom. Each entry: date, what was done, what is next, open questions.

## 2026-12-03 Project chosen and folder created

Done: reviewed the project brief and rubric, the course code (module 5 automation) and Databricks Free
Edition limits. Chose ideas A and D. Defined the product output, the human role and the interface. Created the
folder skeleton, `AGENTS.md` and `_docs/` (draft plan, process, decisions, writing style, team roles).

Next: M1. Initialise git and the GitHub repo, set up uv, pytest, ruff and CI, create the Free Edition
workspace, and test which data sources are reachable from serverless compute.

Open questions: the user's review of the draft plan, the repo name, the constituent list source (gate 1).

## 2026-12-05 M1 setup and feasibility

Done: public repo, milestones M1 to M8, M1 issues 1 to 5, dependencies and CI. Sample downloads for all
sources with tests. Asset Bundle deployed and the hello-world job ran. All Free Edition checks passed.

Next: the user decides gates 1 and 3 and reviews M1. Then M2 (data pipeline).

Open questions: gates 1 and 3. For M2, the lag rules for US series and pre-2016 CPIH, CPIH or CPI before 2013,
licence terms for publishing the snapshot, sector label mapping, 100x unit repair, and whether the lower
version bounds in `pyproject.toml` need loosening for serverless.

## 2026-12-06 M2 data pipeline

Done: gates 1 and 3 recorded and M1 issues closed. Download scripts (backfill and daily), silver rules with a
quarantine table, Lakeflow pipeline, the `ftse-daily` job, parquet export and local mode. First QA pass failed
(dividends missing from adjusted prices, three funds left, bad highs and lows, no proven build from empty). All
fixed, rebuilt from empty and sent back to QA.

Next: user review of M2, then M3 (features, targets, publishable snapshot, EDA).

Open questions: monthly GDP (drop or add), the four stocks quoted in dollars or euros, benchmark basis at
gate 2, whether FRED yields should lag two days, and a Hugging Face write token for the M3 snapshot.

## 2026-12-07 M3 features and EDA

Done: M2 review decisions applied (GDP dropped, four stocks converted to sterling, lags that match a live run,
FTAL.L as the total-return benchmark, no publication of Yahoo-derived data). Features, targets, data dictionary
and EDA notebook. Databricks feature tables, targets table and a parity check that passes. QA failed the first
version because features changed with the anchor of the adjusted close. Fixed, rebuilt and sent back to QA.

Next: the user decides gate 2 and reviews M3. Then M4 (return models).

Open questions: gate 2. Whether to edit or delete earlier QA comments on issues 6 and 7, which quote a few Yahoo
prices and returns.

## 2026-12-08 M4 return models

Done: gate 2 recorded, M3 issues closed, QA comments with Yahoo values replaced and a rule added. Seven models
compared with purged folds, MLflow tracking, block intervals and a threshold rule. QA passed the models and found
that the first threshold rule ignored costs. Fixed and rerun. Predictions reproduced.

Next: the user decides gate 4 and reviews M4. Then register the chosen model in Unity Catalog and start M5 (tail
risk).

Open questions: gate 4. Whether the rule against return values also covers backtest results such as annual
growth and maximum drawdown (needed for M6 and the README).


## 2026-12-09 Gate 4 and M5 start

Done: gate 4 applied by the preset rule with a paired block bootstrap (all intervals include zero, so the
one-signal baseline wins). Diagnostics of training against fold, validation and test AUC, with a regularised
XGBoost that changed nothing. Publication rule and outside-comment rule added to AGENTS.md. M6 changes recorded.
Further XGBoost work is optional and parked.

Next: M5 tail-risk overlay, which ends at gate 5.

Open questions: gate 5 (tail-risk definition).

## 2026-12-09 M5 tail-risk overlay

Done: gate 5 recorded (option A with refinements). New target column for the worst dividend-adjusted close.
Frequency (logistic) and severity (gamma) models, expected loss, sizing function, calibration by decile, year
and sector, with and without macro features, and a notebook. Without macro features is better calibrated.

Next: QA of the tail-risk code, then the user reviews M5. Then M6 with the planned changes.

Open questions: none on Databricks (the daily job rebuilt the targets table with the new column). The sizing settings are
chosen on validation in M6.

## 2026-12-09 M6 simulation

Done: M5 accepted. Rank and macro-change variants, walk-forward and fixed predictions, tail baseline and macro
retest, sim1 to sim4 with an exact simulation, January 2022 members rerun, deep dive and notebook. All choices
were made on validation.

Next: QA of the simulation and look-ahead, then gate 6 (best strategy and benchmark). Then M7.

Open questions: gate 6. Turnover stays high. Whether to widen the hold rank grid.

## 2026-12-10 M6 closed, M7 automation

Done: gate 6 recorded (option A) with the 16-strategy table, exposure-matched benchmark and the fund check for
the January 2022 rerun. M7 built: live models, daily signals with a paper portfolio replay, monitoring, Telegram
message, workflow notebook, Dockerfile, Databricks score task, weekday schedule and a dashboard.

Next: QA of M7, then M8 (README, notebooks top to bottom, reproducibility check from a clean clone).

Open questions: Databricks refused to start job runs on 10 Dec, so the score task and dashboard are untested
there. A Telegram bot token is needed from the user. The Dockerfile has not been built.

## 2026-12-11 M7 stays open, M8 started

Done: schedule paused, refusal error recorded, signal sheet now lists every stock with a reason, README wording
on the exposure-matched line fixed, first full README written (results, data, method, how to run, limits).

Next: retry one manual Databricks run in the morning, then verify the score task and dashboard and unpause the
schedule if it passes (record on #23). Build the Docker image once Docker Desktop is running. Then M8: run every
notebook top to bottom, check the README against the outputs, and a reproducibility check from a clean clone.

Open questions: Telegram (the reply left the choice blank, so it stays unconnected). Whether the clean-clone
check should include the full download (long) or start from saved files.

## 2026-12-11 M8: clean clone, Docker, notebooks

Done:
- One manual Databricks run was refused again with the same message. The schedule stays paused. The README says
  plainly that the score task and dashboard have not run on Databricks.
- Telegram skipped by the user's cut order. The sender code stays untested and is listed as future work.
- Docker image builds (4 minutes). The snapshot run with the data folder mounted scored the latest date in about 1
  minute. The entrypoint now uses `--no-dev`.
- Clean clone with the full download ran end to end in about 46 minutes. Timings and a quick option are in the
  README. A rerun from saved parquet gave an identical comparison table.
- Notebooks 00 and 02 to 05 run top to bottom without errors. Outputs hold aggregates only. 142 tests pass.

Found: a fresh download (11 Dec) gives a different validation ranking, so a different strategy comes first. The
README states this. The chosen strategy stays the one picked on the 7 Dec download (gate 6).

Next: user review of M8. Retry Databricks once the limit resets, then unpause the schedule.
Open: keep the 7 Dec result as the reported one, or freeze a snapshot for reviewers?

## 2026-12-11 Reproduction diagnosis and pinning

Done: compared the 7 and 11 Dec downloads (same universe, same tickers, 3 more days, raw prices unchanged,
dividends revised for 33 tickers). Added the committed universe, `--end-date`, fingerprints and a compare script,
with tests (147 pass). The control run gave an identical table. The pinned run at 4 Dec reordered the six random
forest strategies. README updated, internal labels removed. Schedule stays paused.
Next: user runs Databricks once on 13 Dec. If it passes, unpause.
Open: none.

## 2026-12-13 Course requirements table

Done: added a "Course requirements" section to the README, checked against the rubric on GitHub. The vectorised
sim1 was missing (the rubric's mandatory simulation point), so I added `simulation/vector.py`, a test and
`outputs/vectorised_sim1.csv`. It is approximate and differs from the exact simulation. The README no longer
calls `daily_signals.py` a scheduled mode, since no cron entry is committed. Claimed 32 of 36. Not claimed:
exceptional profitability, broker API, reviewer bonus. 151 tests pass.
Next: the user's manual Databricks run, then unpause the schedule if it passes.
