# Process

Adapted from the Health Pricing projects, with a shorter timeline (3–13 Dec 2026).

## Tasks

- Tasks live in GitHub issues, one per session or small group. Each belongs to one milestone (M1 to M8,
  `_docs/plan.md` section 6). Label decision-gate tasks `decision-gate` and optional tasks `optional`.
- Each task follows `_docs/task-template.md`. The engineer writes or tightens its acceptance criteria before
  starting.
- Acceptance criteria must be bounded. Name the exact items, or the exact test that covers them.
- If a task reaches a decision gate (`AGENTS.md`), stop and ask the user.
- If time is short, follow the cut order in `_docs/plan.md` section 8.

## Roles

- Engineer: writes the task's criteria if needed, implements it and tests it, following
  `_docs/team/software-engineer.md`.
- QA (lite): checks the result against the acceptance criteria in a fresh session or subagent, following
  `_docs/team/qa-engineer.md`. Used only where the QA scope below requires it.

## Lifecycle

1. Pick the next open task and check its acceptance criteria
2. Engineer implements it, with tests
3. If the task is in QA scope, QA verifies it. On FAIL, back to step 2 with the QA comment as input. After two
   FAIL rounds, stop and escalate to the user
4. Otherwise, the engineer records a self-check against each criterion as a comment on the issue
   (`gh issue comment`)
5. Close the task
6. Stop at any decision gate, and at the end of each milestone for the user's review

## QA scope (lite)

- QA runs for data validation (M2), feature and target construction (look-ahead), model outputs (M4, M5),
  simulation code (M6), and any task the user flags.
- For a task in QA scope, the engineer spawns the QA subagent without asking. Related tasks may be batched
  into one QA pass.
- Everything else (setup, documentation, notebooks, refactoring, Databricks plumbing) gets tests plus a
  recorded self-check.
- Style and grammar notes are never blocking. Only the automated writing-style test counts.
- QA does not fix code. It posts PASS or FAIL per criterion.

## Token-saving tactics

- Start a fresh session for each task or small group of related tasks.
- Keep reports under 150 words: what changed, the test summary line, and anything the user must decide.
- Run targeted tests while working. Run the full suite once a day.
- Read only the files a task needs. Prefer `grep` and targeted reads.
- Do not re-verify closed tasks.
- Ask before starting work outside `_docs/plan.md`.
