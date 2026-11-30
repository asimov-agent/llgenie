# 2026-11-30 — the orchestrator tick reads the real board in a delegated shell (#3421)

Issue: [#3421](https://github.com/asimov-agent/llgenie/issues/3421)
PR: opened from `agent/issue-3421-tick-board-db-fallback` against `main` (ready-for-review, closes #3421)

## Verified

- Measured at freshly fetched canonical `origin/main`
  `d9fd94f361d70e12c06c3707465da73a6c8e444e` (AGENTS.md 109563 bytes / 1602 lines):
  `agents/llgenie-planner/scripts/tick_board.sh:130` read sections C/D's board only from
  `hermes kanban list --json 2>/dev/null`. In a delegated shell the CLI answers
  `kanban: delegate_task child contexts cannot mutate Kanban tasks or boards`; stderr is
  discarded and C/D print an all-zero board while the real DB held running 10 / blocked 18 /
  scheduled 7 / todo 2.
- Targeted suite in the test image: `python -m pytest --noconftest -p no:cacheprovider
  tests/test_tick_board.py -q` → `10 passed`. The discriminating case (delegated +
  populated fixture DB) prints `running 2 / ready 1 / blocked 2` in section D and names
  the READY card; the empty-board control prints zeros.
- Negative control: the same tests with `SCRIPT` pointed at the pre-fix script from
  `git show HEAD:agents/llgenie-planner/scripts/tick_board.sh` → `1 failed, 9 passed` —
  the populated delegated case alone reddens on the old source. Restored source → 10 passed.

## Decisions

- The read-only DB fallback goes through the EXISTING `KANBAN_JSON` seam, not a second
  counter: sections C/D keep their counting and ownership logic byte-identical.
  `hermes kanban list --json` stays primary for non-delegated shells and an explicit
  `KANBAN_JSON` still outranks both; the CLI's delegated-context guard is untouched.
- Read-only `sqlite3.connect(file:<KANBAN_DB>?mode=ro, uri=True)` cannot mutate the board.
  A missing/unreadable DB is an empty board, never a fabricated busy one.
- No out-of-scope work was folded in: no merge, no push to main, no auto-merge, no worktree
  prune, no edit to PRs #3415 / #3376 / #3383 / #3388, no change to the status-keeper post.

## Gate record

- `make openspec-validate NAME=tick-board-delegated-db-fallback` rc 0;
  `make changes-index` regenerated the one-row index entry.
- Full host gate results and the PR head/checks are recorded in the finish comment on
  #3421 and in the PR body; no draft, no merge.
