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
