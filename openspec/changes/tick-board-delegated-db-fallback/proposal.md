# Proposal: tick-board-delegated-db-fallback

## Why

Issue #3421 (planner dispatch from the #1245 state-sheet relay). Measured at canonical
`origin/main d9fd94f361d70e12c06c3707465da73a6c8e444e` (AGENTS.md 109563 bytes / 1602 lines):
`agents/llgenie-planner/scripts/tick_board.sh:130` takes sections C/D's board snapshot from
`hermes kanban list --json 2>/dev/null`. In a delegated worker shell
`HERMES_DELEGATED_CHILD_CONTEXT` is set and the CLI answers
`kanban: delegate_task child contexts cannot mutate Kanban tasks or boards`; stderr is discarded,
`KANBAN_SRC` is empty and both sections print an all-zero board. The same pass read the real board
read-only from `$HOME/.hermes/kanban.db` and got running 10 / blocked 18 / scheduled 7 / todo 2.
A state sheet that says "nothing running, nothing waiting" is worse than no sheet: it drives
dispatch against a board that does not exist.

## What Changes

- In `tick_board.sh`, when `HERMES_DELEGATED_CHILD_CONTEXT` is set and the existing `KANBAN_JSON`
  seam was not supplied, derive `KANBAN_SRC` from a **read-only** SQLite query of `KANBAN_DB`
  (default `$HOME/.hermes/kanban.db`) in the same `[{"id","assignee","status","title","created_by"}]`
  shape the CLI returns. Section D's existing `KANBAN_DB`/`KANBAN_RUNS_JSON` seam is the model;
  sections C/D's counting code is untouched.
- Non-delegated shells keep `hermes kanban list --json` as the primary source. An explicit
  `KANBAN_JSON` still outranks both. No board mutation, no CLI guard change, no new dependency.
- `tests/test_tick_board.py` gains a discriminating fixture: delegated context plus a populated
  temporary SQLite board must produce the fixture's nonzero counts; an empty board still produces
  zeros; a non-delegated shell still reads the CLI seam.

## Impact

- Affected spec: `tick-board-db-fallback` (new capability).
- Affected files: `agents/llgenie-planner/scripts/tick_board.sh`, `tests/test_tick_board.py`,
  the dated agent-wiki note and `CHANGES.md`.
- Out of scope: the CLI's delegated-context guard, the status-keeper post, PRs #3415/#3376/#3383/#3388,
  any merge/push to `main`, any worktree prune.

## Technical

Proof at the cut: `git show origin/main:agents/llgenie-planner/scripts/tick_board.sh | sed -n '130p'`
is the single-line `KANBAN_SRC` assignment; `sed -n '155,165p'` is the read-only DB seam to copy.
At `d9fd94f3` the real board's `tasks` table has columns `id, assignee, status, title, created_by`.
The negative control runs the new test against the pre-fix script (counts zero) and the fixed script
(counts nonzero) against the same fixture DB.
