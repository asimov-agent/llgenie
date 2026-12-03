# Proposal: dead-head-sweep-trend-line

## Why

PR #5058 shipped the cross-branch dead-head sweep, but its own acceptance line is unprovable from
the log it writes: `render_sweep` reports what the sweep touched (72 cancelled, 0 skipped, ...) and
never says how deep the producer queue was before the sweep or how deep it is after. Issue #5057
measured the baseline from the workflow-runs API by hand (98 queued dispatches, 72 parked on
superseded heads) precisely because the gate does not print it. Without before/after numbers in the
same verdict line, a week of clock passes carries no trend a reviewer can read, and a queue that
keeps growing looks identical to one the sweep is holding down.

Measured 2026-12-03 15:13Z on `origin/main` (`b489fb76f`): `engine-build` has 11 `pending`
dispatches, all on the two live heads (`bdf77f21cc` x6, `965b4586e2` x5); the 72 superseded-head
dispatches are gone from the list. The sweep has not had a clock pass yet — its
`11 */2 * * *` schedule (PR #5054) merged at 12:47Z and has produced no run — so the only number
available is the hand-count above. That is the gap this change closes: the sweep must state the
queue depth it found and the depth it left.

## What Changes

- `scripts/check_zero_job_pending.py`: `sweep_dead_heads` returns the roster together with the
  queued-dispatch count read BEFORE the cancels and the count re-read AFTER them, and
  `render_sweep` prints both in its verdict line:
  `dead-head sweep: engine-build queue 98 queued -> 26 queued after 72 expired (…)`.
  The after-count is a fresh read of the run list, not `before - cancelled`: a phantom row GitHub
  never evicts (#2600) must show up as remaining queue depth, not as a successful cancel.
- `tests/test_check_zero_job_pending.py`: the sweep tests assert the line names both numbers, and a
  new test drives the case where a cancel is refused (`already`) so the after-count still counts the
  row.
- `docs/BOTS.md` documents the verdict line's before/after pair.

## Impact

- Affected spec: `zero-job-pending` (MODIFIED requirement: the sweep verdict names the queue depth
  before and after the sweep).
- Affected code: `scripts/check_zero_job_pending.py`, `tests/test_check_zero_job_pending.py`,
  `docs/BOTS.md`.
- Affected lanes: none new — the sweep already rides the `zero-job-pending` clock (issue #2701: no
  new scheduled lane).
- Issue: #5057 (parent #5055, clock parent #5052). The weekly trend read stays open on #5057; this
  change ships only the measurement line.
