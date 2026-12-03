# task-claim-end-state — proposal

Issue: [#5030](https://github.com/asimov-agent/llgenie/issues/5030)

## Why

Issue #5027 taught a claim's kanban task id to age from the board that owns it:
`scripts/bot_claims.py::task_is_live` opens `HERMES_KANBAN_DB` and reads
`SELECT status FROM tasks WHERE id = ?`. That board lives on the host that runs the reviewer.
A CI lane has no board, so the release path the fix added works only where the file exists.
Measured on the untouched tree at `origin/main@80fb66edcdcf57cd0fa19ec0091b8e7d903baa89`
(`python3 scripts/bot_claims.py` repro inside the test container):

- `run_is_live('t_5027_done', board='/nonexistent.db')` -> `None`, so a task-id claim inside its
  announced TTL reads as held in the container - exactly as it did before #5027.
- A thread that already carries the writer's `<!-- bot-done: pr-reviever ... done -->` next to the
  claim still reports `claimed by pr-reviever to verdict it 10 min ago` when the claim is the
  marker the newest-marker tie picks, because the `bot-done` marker names no run at all:
  `DONE_RE` has no `run` group, so nothing ties the release to the run it closes.

The freeze #291 removed for decimal run ids is therefore only half gone for task ids.

## What Changes

- A `bot-done` marker can name the run it closes: `<!-- bot-done: pr-reviever <at> done run=t_8d737592 -->`.
  `run=` is optional, so every marker written before this change still parses.
- `done_comment()` emits that token: explicitly when the leg passes its `run_id`, otherwise from
  `GITHUB_RUN_ID` when the leg is itself a workflow run - so a release names its own run without
  every per-leg call site being rewritten.
- `closed_runs(comments)` is the single reader of published end states, and it lives in
  `scripts/bot_claims.py` (the claim-reader guard forbids a per-leg copy).
- `run_is_live(run_id, gh_call=None, board=None, comments=None)` answers `False` for a task token
  whose token a `bot-done` in the thread closes - a read that opens no sqlite file - and only then
  falls back to the board. A board that cannot answer still answers `None`.
- `_decide()` releases a claim whose run token is closed by a `bot-done` stamped at or after the
  claim, before it ever probes the board; a claim re-opened after an earlier done stays held.
- The reviewer leg that actually writes those claims, `scripts/bot_verdict.py`, stamps the release
  with the token of the claim it closes: `done` reads the bot's newest live `bot-claim` from the
  thread (or takes `--run`), so the end state is published by the writer, not reconstructed by the
  reader.
- The UNKNOWN rule is untouched: a read that cannot answer never releases a claim.

## Not covered

- The `claim`/`done` commands of `scripts/bot_verdict.py` are still invoked as raw python calls,
  not `make` targets, so the wiring guard cannot see the release path. Filed as its own issue:
  [#5032](https://github.com/asimov-agent/llgenie/issues/5032).
