Prompt used to start implementation with Claude Code (M1). Kept for the write-up.

```text
You are starting implementation of the project in this folder. Read these first, in this order:
AGENTS.md, _docs/plan.md, _docs/process.md, _docs/writing-style.md, _docs/decisions.md, _docs/log.md.
Follow AGENTS.md and _docs/process.md throughout. Your role is the engineer (_docs/team/software-engineer.md).

Scope for this session: milestone M1 (Setup and feasibility) only. Stop at the end of M1 for my review.
Today is 5 Dec 2026 and the course deadline is 13 Dec 2026, so keep each task small.

1. Repo and tracker
   - Initialise git, create the public GitHub repo asudarmo/<REPO_NAME> with gh, and push the skeleton.
   - Create GitHub milestones M1 to M8 from _docs/plan.md section 6, the labels decision-gate and optional,
     and the M1 issues using _docs/task-template.md, with bounded acceptance criteria. Gates 1 and 3 get the
     decision-gate label.

2. Tooling
   - Propose the runtime dependencies for the whole project as a short list with one line of reason each
     (for example pandas, pyarrow, yfinance, requests, python-dotenv, scikit-learn, xgboost, statsmodels,
     TA-Lib, mlflow, databricks-sdk, databricks-feature-engineering, huggingface_hub). Wait for my approval
     before adding them (AGENTS.md rule).
   - Then uv sync, make ruff, pytest and CI pass, and update the Commands section of AGENTS.md.

3. Source feasibility from this laptop. For each source, download a small sample with a script in
   src/ftse_trading/data/ and record in _docs/data-sources.md: endpoint or library call, series codes,
   earliest available date, units, update frequency, publication lag and how to get the publication date.
   - yfinance: LLOY.L, AV.L, ^FTAS, ^FTSE, ^FTMC. Check the price unit (GBp or GBP) and look for 100x jumps.
   - FRED: one course series.
   - Bank of England database: Bank Rate, SONIA, 2-year and 10-year nominal gilt yields.
   - ONS: CPIH annual rate, including how to obtain release dates.
   - FTSE 350 constituents with ICB sector: list the possible sources and their survivorship-bias
     limitations for gate 1.

4. Databricks Free Edition feasibility. I am logged in with the Databricks CLI profile `ftse`.
   - Create a minimal Asset Bundle (databricks.yml and resources/) with a catalog, schema and Volume naming
     scheme, and deploy a hello-world serverless job.
   - In that job or a notebook, test and report: (a) whether each source in step 3 is reachable from
     serverless compute, (b) pip install of TA-Lib, (c) databricks-feature-engineering: create a tiny time
     series feature table and build a training set with an as-of join, (d) whether a job can be triggered by
     file arrival in a Volume.
   - Record results in _docs/data-sources.md and _docs/decisions.md.

5. Decision gates. Present gate 1 (universe and survivorship bias) and gate 3 (where each source is
   downloaded: inside Databricks or via GitHub Actions) with the evidence, the options and your
   recommendation. Then stop and wait for me.

Rules for this session:
- Never commit data or secrets. Secrets come from .env (see .env.example) or the Databricks CLI profile.
- Do not create accounts, spend money or change workspace settings without asking.
- Commit after each meaningful step. End with an entry in _docs/log.md.
- Keep your final report under 150 words: what changed, the test summary line, and what I must decide.
```
