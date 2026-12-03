# Proposal: claim-run-token-liveness

## Why

`scripts/bot_claims.py::run_is_live` answers "is the run holding this claim still going?" by
probing GitHub: `gh run view <id> --json status,conclusion` (`scripts/bot_claims.py:244-271`). The
`run=` token was widened to an opaque id in issue #3358, and the reviewer lane publishes its verdict
claims with a KANBAN task id (`run=t_8d737592`), not a workflow run id. Measured on the live board
(2026-12-02, 12 verdict markers, all `run=t_<task-id>`): `gh run view t_8d737592` is not a thing —
the probe raises, `_read_run_is_live` returns `None`, and `occupied()` treats "could not check" as
"still holding". A verdict claim therefore holds its PR for the full announced TTL even after the
verdict lane finished, which is exactly the freeze issue #291 removed for decimal run ids.
GitHub issue: #5027 (the deferred item of #3469, whose PR #5028 taught the reader to *see* the
task-id token; this change teaches it to *age* one).

## What Changes

- `run_is_live` branches on the token's shape: a decimal token keeps the GitHub probe unchanged;
  a non-decimal token is asked of the kanban board, the only place that knows a task's state.
- The board read is `sqlite3` on `HERMES_KANBAN_DB` (default `~/.hermes/kanban.db`), read-only,
  `SELECT status FROM tasks WHERE id = ?`. A status in
  `TERMINAL_TASK_STATUS` (`done`, `archived`, `released`, `crashed`, `timed_out`, `failed`) means the
  work has ended; any other status means it is still open.
- The unknown rule is unchanged and now covers the board too: no db, no table, no such task, an
  unreadable db — `None`, "we could not check", never a release. CI has no board, so a task-id
  claim there behaves exactly as today: it holds until its TTL.
- `released()` reports the board answer in the same sentence shape it uses for a finished run, so
  the skip is never silent.
- `tests/test_bot_claims.py` gains the four states against a throwaway board db built by the test
  (a real sqlite file, the product's own read): terminal task id releases the claim before its TTL
  (with and without its own `bot-done`), a running task id holds, an unreachable or missing board
  keeps the claim live, and a decimal run id still uses the GitHub probe.
- `docs/BOTS.md` states the rule where the claim protocol is documented.

## Impact

- Affected specs: none previously required a board probe; this change adds the requirement.
- Affected code: `scripts/bot_claims.py`, `tests/test_bot_claims.py`, `docs/BOTS.md`. No leg changes:
  the readers already pass `is_live=lambda rid: bot_claims.run_is_live(rid, ...)`
  (`scripts/rebase_bot_sweep.py:179`, `:633`), so the branch is reached without touching a caller.
- Affected GitHub state: issue #5027 body synced with this change; a verdict claim posted under a
  task id stops holding a PR after the verdict task is done, instead of after 4 hours.
- Guard compatibility: the run-liveness read stays inside `scripts/bot_claims.py`, so
  `make check-claim-reader` (#799) is unaffected — the board read is the same reader, not a second
  one.
