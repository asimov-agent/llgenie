# zero-job-pending-clock

## Why

`zero-job-pending.yml` is the only reader that names a `workflow_dispatch` which instantiated zero jobs
and stayed `pending` forever (issue #1410), distinguishes queue-behind from stranded (issue #1704) and
cancels the stranded runs (issue #2600). Its sole trigger is `workflow_run` on `ci-frozen-reaper`,
`types: [completed]` (re-pointed there on 2026-11-15 in commit `946abb165` when issue #2702 retired the
queued-alarm source it originally rode).

Measured on 2026-12-03, the chain delivers nothing: the workflow (`403822620`) is active, has 54 runs,
all `workflow_run`, and none after 2026-11-15T09:58:36Z - the day it was wired to the reaper. The reaper
(`405462824`) is active and completes on its `schedule` (92 runs, newest 2026-12-02T13:58:44Z, success),
the roster name matches the reaper's top-level `name:` character for character, there is no job-level
`if` filter, and the file sits on the default branch. Of the repo's four `workflow_run` consumers, the
three whose source runs originate from `pull_request`/`push` ran that same day; the one whose source is a
scheduled run has never fired. A `workflow_run` follower whose source is a schedule-originated run is
therefore not a cadence, and a monitor with no cadence is a gate nobody runs.

Consequence in flight: on 2026-12-03, 35 `engine-build` dispatches sit `pending` with zero jobs behind the
pin-bump waves of PR #5048 and PR #5013. Nothing classifies them or clears the stranded tail.

## What changes

- `.github/workflows/zero-job-pending.yml` gains its own clock: `- cron: "11 */2 * * *"` - every two
  hours at minute 11, the free odd minute beside the reaper's `:19`/`:27` sweep, so the zero-job sweep
  still follows the frozen-run sweep. The `workflow_run` pairing on ci-frozen-reaper is kept as a
  secondary, event-driven trigger.
- The header's trigger comment is rewritten to state what was measured (the schedule-originated chain
  never delivered a run) instead of the stale claim that every odd minute is owned.
- `scripts/check_ci_discipline.py::SCHEDULE_ALLOW` gains the lane with its rationale, so the discipline
  gate describes reality in both directions (issue #2701).
- `agent-wiki/2026-12-03-zero-job-pending-clock.md` + a `docs/changes.d/` fragment record the change,
  referencing issue #5052.

## Not covered

Nothing deferred: the platform question of why GitHub delivers `workflow_run` for event-originated
source runs but not for schedule-originated ones is recorded as a measurement in the workflow header,
and the fix does not depend on the answer.
