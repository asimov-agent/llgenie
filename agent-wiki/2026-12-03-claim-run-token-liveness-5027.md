# 2026-12-03 — a claim's run token is aged by the system that owns it (issue #5027)

`scripts/bot_claims.py:54` publishes the claim's `run=` as `RUN_TOKEN=*** — either a
decimal GitHub workflow run or a kanban task id (issue #3358). Its liveness reader
`run_is_live` → `_read_run_is_live` only knows the first shape: it calls
`gh run view <token> --json status,conclusion`. Measured at head `11bfbe459` (issue #5027): that
call raises for `t_8d737592`, the probe returns `None`, `occupied()` treats UNKNOWN as "still
holding", and a verdict claim whose reviewer task finished hours earlier keeps its PR frozen for
the full announced TTL — exactly the freeze issue #291 removed for decimal ids. This is the
`Not covered` item of #3469; PR #5028 taught the reader to SEE a task-id token, this change teaches
it to AGE one.

## What changed

- `scripts/bot_claims.py` branches on the token's SHAPE, and keeps both branches in the one reader
  that `make check-claim-reader` (#799) allows: a decimal token still asks GitHub, unchanged; a
  non-decimal token is a kanban task id and is read from the board (`HERMES_KANBAN_DB`, default
  `~/.hermes/kanban.db`) with `SELECT status FROM tasks WHERE id = ?`.
- `TERMINAL_TASK_STATUS = {"done", "archived", "released", "crashed", "timed_out", "failed"}` — the
  states the board reports for finished work (read from the board's own status vocabulary). Every
  other status is open, so the claim holds.
- Any board the reader cannot read — no file, no `tasks` table, no such task, a blank status, an
  sqlite error — returns `None`, and `None` never releases. "We could not check" is not "it is gone"
  (#291), and the reader opens the board read-only (`?mode=ro`): a claim reader never writes a board.
- The answer is cached per token in `_LIVE`, so one token costs one read per process, as the run
  probe already did.
- `docs/BOTS.md` states the rule next to the claim protocol it belongs to.

## Measured

- `python3 -m pytest tests/test_bot_claims.py -q` → 22 passed, rc=0 (5 new tests over both token
  shapes: a `done` task releases and `released()` names the token; `running`/`ready`/`review`/
  `blocked` hold; an unreadable board answers `None` and the claim still holds; a decimal id still
  asks GitHub and never opens the board; every terminal status releases and the cache is read once).
- Regression control on the pre-fix tree (`git checkout origin/main -- scripts/bot_claims.py`, same
  tests): 5 failed, rc=1 — a task-id claim inside its TTL with a terminal board status still reads
  as held.
- `make -s check-claim-reader` rc=0: the run-liveness read stays in `scripts/bot_claims.py`.

## Status

Landed as the deferred half of #3469. `scripts/rebase_bot_sweep.py:177-179` needs no change: it
already passes its gh runner into `run_is_live`, and the token shape now decides the transport.
