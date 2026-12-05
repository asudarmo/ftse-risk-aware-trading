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
