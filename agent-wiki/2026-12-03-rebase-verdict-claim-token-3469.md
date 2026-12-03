# 2026-12-03 — the rebase sweep reads the reviewer's run token as written (issue #3469)

`scripts/bot_claims.py:54` publishes the run token as `RUN_TOKEN=*** — a decimal
workflow run or a kanban task id (issue #3358, measured across 12 live verdict markers, e.g.
comment `7259575162` on PR #3326). `scripts/rebase_bot_sweep.py:358` re-spelled the same field as
`run=(\d+)`. Measured at head `92e6f1922`: `bot_claims.CLAIM_RE` parses
`<!-- bot-claim: llgenie-pr-reviever … verdict ttl=45m run=t_8d737592 -->`, while
`VERDICT_CLAIM_RE` does not — `live_verdict_holder()` returns `None` for that marker and the sweep
rebases a PR whose verdict is still in flight (issue #3271). This is the consumer half of the
claim protocol; #3270/#3276 define the record, #3271 taught the sweep to read it, and #3469 is the
token grammar the reader was missing.

## What changed

- `scripts/rebase_bot_sweep.py`: `VERDICT_CLAIM_RE`'s run group is built by concatenating
  `bot_claims.RUN_TOKEN`, so the two grammars cannot drift. `run` is kept as an opaque string
  instead of `int(m.group("run"))`: a token `run_is_live` cannot resolve is UNKNOWN, and UNKNOWN
  never releases a claim ("we could not check" is not "it is gone", #799).
- No new reader is added: the sole `gh run view` liveness reader stays
  `scripts/bot_claims.py::run_is_live` (enforced by `make check-claim-reader`).
- `tests/test_rebase_bot_sweep.py`: a shape table over both tokens (task id and decimal), the
  release rule for a task-id claim (own `bot-done`, announced TTL, or an ended run release; a
  foreign `bot-done` does not), and a sweep-level assertion that the deferral line reaches the
  tracker with the holder named.

## Verified

- Defect reproduced on the current tree at head `92e6f1922`: `CLAIM_RE` parses the task-id claim,
  `VERDICT_CLAIM_RE` does not, and `live_verdict_holder([task-id claim])` is `None` while the
  decimal claim returns `pr-reviever`.
- Negative control: with the pre-fix pattern restored and the new tests in place, the three new
  tests fail (`3 failed, 1 passed, 94 deselected`, rc=1). With the fix, the whole file passes:
  `pytest tests/test_rebase_bot_sweep.py` rc=0, 98 passed in `llgenie/test:latest`.
- At the changed head: `make lint` rc=0, `make check-claim-reader` rc=0 (one reader, #799),
  `make check-workflows` rc=0, `make check-wiring` rc=0, `make check-docs` rc=0,
  `make changes-index` rc=0, `make check-package-layers` rc=0 and
  `make openspec-validate NAME=rebase-verdict-claim-token` rc=0. No merge, no push to `main`.

## Not covered

- The producer side (`agents/llgenie-pr-reviever/…/verdict-writeback-claim.md`) already instructs
  the reviewer to write a kanban task id; that document is unchanged here.
- `bot_claims.occupied()` already accepts `int | str` run ids (#3358); no change to the generic
  claim reader is needed.

## References

- Issue: #3469 (this note's change). Implementing PR is linked from that issue's timeline.
- Related: #3271 (verdict deferral), #3270 (claim record), #3358 (task-id run token), #799 (one
  liveness reader).
