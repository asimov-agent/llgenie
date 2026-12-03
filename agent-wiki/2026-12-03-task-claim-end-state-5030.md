# A published `bot-done` names the run it closes — 2026-12-03 (issue #5030)

Measured at canonical `origin/main@80fb66edcdcf57cd0fa19ec0091b8e7d903baa89` (AGENTS.md 109563 bytes /
1602 lines). This note records the change on branch `fix/task-claim-end-state`, which closes issue
#5030 and lands as PR #5033.

## The defect

Issue #5027 taught `scripts/bot_claims.py` to age a claim's kanban task-id token from the board that
owns it (`task_is_live` opens `HERMES_KANBAN_DB`). That board lives on the host that runs the
reviewer. A CI lane has no board, so for every task-id claim the new liveness path reads `None` -
which by the UNKNOWN rule never releases anything. The freeze #291 removed for decimal run ids was
therefore only half gone.

Measured on the untouched tree in the test container:

- `run_is_live('t_5027_done', board='/nonexistent.db')` -> `None`.
- A thread carrying the writer's `<!-- bot-done: pr-reviever ... done -->` next to the claim still
  reports `claimed by pr-reviever to verdict it 10 min ago` when the claim is the marker the
  newest-marker scan picks: `DONE_RE` has no `run=` group, so nothing ties the release to the run it
  closes.

## Negative control (before the fix)

In a scratch copy of the base tree with ONLY the new test file copied in
(`python -m pytest tests/test_bot_claims.py -q --noconftest`): **collection fails** at
`done_comment(..., run_id=...)` with `TypeError: done_comment() got an unexpected keyword argument
'run_id'` - the release a CI reader needs cannot even be written at the old shape.

## What changed

- `scripts/bot_claims.py`: `DONE_RE` accepts an optional `run=<token>` using the same
  `[A-Za-z0-9_.-]+` grammar as `CLAIM_RE`/`DEFER_RE`; a marker written without it still parses.
  `done_comment()` emits the token from its `run_id` argument, or from `GITHUB_RUN_ID` when the leg
  is itself a workflow run (`own_run()`), so a release names its own run without rewriting every call
  site. `_run_token()` still rejects anything unsafe, so the widened line cannot inject a marker.
- `scripts/bot_claims.py::closed_runs(comments)` is the single reader of published END states (the
  claim-reader guard forbids a per-leg copy); `_decide()` releases a claim whose run token a
  `bot-done` closed at or after the claim, before probing any board. A claim written after the
  release stays held.
- `run_is_live(run_id, gh_call=None, board=None, comments=None)`: a task token whose published state
  closes it answers `False` with no sqlite opened; otherwise the board read stands and still returns
  `None` when the board cannot answer. The published state is consulted before the per-process cache.

## Verification

- `docker run --rm -u "$(id -u):$(id -g)" -v "$PWD":/repo:rw -w /repo -e HOME=/tmp llgenie/test:latest
  python -m pytest tests/test_bot_claims.py -q` -> **27 passed** at the changed head (5 new tests:
  the widened marker, the legacy marker, the CI-side release with a live-status board present as the
  control, the unpublished case, the re-claim ordering guard).
- `make test-unit`, `make check-claim-reader`, `make check-docs`, `make check-wiring`, `make lint`
  green at the changed head; no gate weakened.

## Not covered

- The reviewer leg that writes the verdict claim and its `bot-done` lives in the host's Hermes
  profile, outside this repo; publishing its task token there is tracked as its own issue.
