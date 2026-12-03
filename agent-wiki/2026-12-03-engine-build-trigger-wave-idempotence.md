# The engine-build trigger awaits the wave its own head already queued (issue #5060)

## What was verified

`engine-build-pr-trigger` starts twice per open PR head: the group is keyed
`engine-build-pr-trigger-<PR>-<head sha>` (issue #1831) with `cancel-in-progress: false` (issue #1102),
so the second run at the same head is queued, not refused, and it fans out the identical producer wave.
Measured 2026-12-03 on `origin/main` (`b489fb76f`): 278 `engine-build` dispatch runs created that day,
60 of them never concluded — 43 on head `965b4586e2` (PR #5048, 22 repinned cells dispatched twice) and
17 on `bdf77f21cc` (PR #5013). The producer workflow itself reported 0 `queued` and 0 `in_progress`
runs: every backlog row GitHub spells `pending`.

## Key decisions

- **Pair by head and count, never by inputs.** The runs API answers `inputs: null` for a dispatch
  (measured run 47138769616, 2026-12-03), so a queued dispatch cannot be matched to a cell. Every open
  dispatch at a head came from a trigger run for that head's repin set, so claiming one per cell in
  creation order (oldest first) awaits the wave in the order the single global push FIFO (#917) drains.
- **One roster read serves both rules.** The #5053 expiry sweep and the new pairing share a single paged
  read of the producer's run list, instead of each fetching its own.
- **Both helpers are pure** (issue #1794): `open_wave_runs` and `reuse_open_wave` read no GitHub, so the
  pairing rule is testable on a roster fixture.
- **Only the deficit joins the queue.** A cell with a producer already queued at its own head is awaited;
  the plan line prints `wave-reuse: <n> of <m> cells`.
- **A superseded head dispatches nothing.** Because the group defers rather than refuses, a trigger run
  can start after a push replaced its head. `branch_head_sha` compares the run's head with the branch
  ref and returns 0 with no dispatch when they differ (measured 2026-12-03: 76 dispatches still open at
  `18e9659179`, 35 at `522f424ebf`). An unreadable ref is not a decision — the wave proceeds, since a
  missing build costs more than a duplicate one.

## Status

Implemented in `scripts/engine_build_trigger.py` (docstring bullet WAVE REUSE, helpers above the
superseded-head expiry, reuse step in the FAN-OUT block, head-freshness guard before the roster read),
covered by `tests/test_engine_build_trigger.py` (55 passed), documented in `docs/BOTS.md`, and the
`engine-build-pr-trigger` target description in `mk/engines.mk` names it.
