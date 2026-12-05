# Acceptance ticks are now guarded by the vehicle they ride on (#3528)

Date: 2026-12-05. Issue: #3528. PR: see `docs/changes.d/2026-12-05-acceptance-tick-green-vehicle-3528.md`.

## What was verified against the spec

- The measured defect: issue #3422 carried 4/4 ticked acceptance criteria while its only open
  closing PR (#3434, head `621066e9648ccab110533f2e7b3e9e40eac336cb`) had a completed run
  `46440659548` whose `linux / lint` job `142145688869` failed on `_secret-scan-history`.
- `scripts/acceptance_writeback.py` now refuses a write-back when any open PR whose body carries an
  adjacent `closes|fixes|resolves #<issue>` has a completed check-run at its live head concluding
  `failure`, `cancelled` or `timed_out`. `scripts/review_finalize.py::finalize` calls the same guard.
- The four spec scenarios are covered by tests in `tests/test_acceptance_writeback.py` and
  `tests/test_review_finalize.py` (48 passed, rc=0).

## Key decisions

- The guard reads **check-runs at the head**, not workflow runs: the head is what a reviewer sees
  and what a merge would land. Only the newest attempt per check name counts, so a re-evaluated
  green attempt does not stay red on an older failure.
- In-flight is not red. The issue's negative control is explicit: a `queued`/`in_progress` lane
  proves nothing about failure, so it must not hold the tick.
- An unreadable wire is a refusal, not a pass: a guard that cannot read the vehicle cannot claim it
  is green (same posture as #2288).

## Current status

Implemented in the `feat/acceptance-tick-green-head` worktree; unit lane green locally; PR opened
against `asimov-agent/llgenie:main`, left for CI to merge.
