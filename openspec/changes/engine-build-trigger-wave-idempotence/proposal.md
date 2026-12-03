# Proposal: engine-build-trigger-wave-idempotence

## Why

Issue #5060, measured 2026-12-03 on `origin/main` at `b489fb76f` from the Actions API for
`engine-build.yml` (workflow 395994204): that day the producer carried **278 dispatch runs, 60 of them
never concluded**, and the backlog is not spread over cells — it is concentrated on two heads:
`965b4586e2` (PR #5048) **43** unconcluded dispatches, `bdf77f21cc` (PR #5013) **17**. One head does not
have that many cells: the same head dispatches the same wave more than once.

The trigger is already scoped to a head — its concurrency group is
`engine-build-pr-trigger-<PR>-<head sha>` with `cancel-in-progress: false` (issues #1831, #1102), and
PR #5053 made it pass `HEAD="$PR_HEAD_SHA"` so it can expire dispatches queued for a head this PR
already replaced. What neither does is stop **two trigger runs at the same head** from each dispatching
the identical wave: measured 2026-12-03, `965b4586e2` had trigger runs starting 15:09:46 and 15:10:05,
`bdf77f21cc` at 15:09:02 and 15:10:05. A queued run in the same group is not refused, it is deferred —
and when it starts it re-dispatches every cell.

Every `push=true` dispatch joins the ONE global `engine-build-push` FIFO (`engine-build.yml:90`, issues
#917/#621, `queue: max` = up to 100 pending runs). So a duplicated wave is not free: it occupies 60% of
the group's capacity with builds no merge will use, and it is the pressure behind the zero-job lanes
(#5055, #5057) and the wait-bound expiries (#2892).

## What Changes

- `scripts/engine_build_trigger.py` reads the producer's queued roster ONCE per run and applies it
  twice: `superseded_queued_runs` (already shipped, #5053) expires dispatches from a head this PR
  replaced, and a new `open_wave_runs` predicate collects the dispatches queued AT this head.
- Before the fan-out, the trigger pairs each cell it would dispatch with a dispatch already queued at
  its own head (`reuse_open_wave`, pure and hermetic). A cell with an open producer **awaits that run**
  instead of dispatching a second one; only the deficit (cells with no queued producer) is dispatched.
  The pairing is by head and count, not by run inputs: the runs API reports `inputs: null` for a
  dispatch (measured run 47138769616), so the cell identity of a queued dispatch is not readable.
- Both decisions print what they found and what they did (issue #1796), so the log states the reuse
  rather than silently skipping a dispatch.
- The trigger also checks its own head against the branch ref (`branch_head_sha`, read through the same
  `_gh` seam). The concurrency group defers rather than refuses, so a run can START after a push
  replaced its head; measured 2026-12-03, superseded heads still carried waves — 76 dispatches at
  `18e9659179`, 35 at `522f424ebf`. A run whose head the branch no longer has dispatches nothing and
  exits green; an unreadable ref is not a decision and the wave proceeds as before.
- `docs/BOTS.md`, `docs/changes.d/` and `agent-wiki/` document the reuse rule with the measured numbers.

## Impact

- Affected spec: `engine-build-trigger` (ADDED requirement: a trigger run never dispatches a producer
  for a cell that already has one queued at its own head).
- Affected code: `scripts/engine_build_trigger.py`, `tests/test_engine_build_trigger.py`.
- Affected lanes: `engine-build-pr-trigger` only; no new trigger, so `check-ci-discipline` is
  untouched (#2701).
- Related: #5053/#5056/#5058 (dead-head expiry and the repo-wide sweep) handle heads a push replaced;
  this change handles the same head dispatching twice.
- Issue: #5060 (parent lane #5055, trend #5057).
