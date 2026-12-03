# The zero-job-pending watchdog gets its own clock (issue #5052)

## What was verified

`zero-job-pending.yml` is the only reader that names a `workflow_dispatch` which instantiated zero jobs
and stayed `pending` (issue #1410), classifies queue-behind versus stranded (issue #1704) and cancels
the stranded run (issue #2600). Measured on 2026-12-03 the lane has not run in 18 days: workflow id
403822620 is active, has 54 runs, all `workflow_run`, newest 2026-11-15T09:58:36Z - the day the roster
was re-pointed onto `ci-frozen-reaper` (commit `946abb165`, issue #2702). The source is alive and
completes on its own schedule (id 405462824, 92 runs, newest 2026-12-02T13:58:44Z, success), the roster
name equals the source's `name:` byte for byte, and there is no job-level `if` filter. The three
`workflow_run` consumers whose sources originate from `pull_request`/`push` ran that day; the one whose
source is a clock did not.

Meanwhile 35 `engine-build` dispatches sat `pending` with zero jobs behind the pin-bump waves of PR
#5048 and PR #5013 - the exact class the watchdog exists to name and clear.

## Key decisions

- The lane declares its own `schedule: - cron: "11 */2 * * *"`. Minute 11 is the free odd minute beside
  the reaper's `:19`/`:27` pair; `test_no_workflow_shares_a_minute` proves no bot owns it.
- The `workflow_run` pairing on ci-frozen-reaper is kept as a secondary trigger rather than deleted: if
  the source ever completes from an event, the sweep still follows it immediately.
- `scripts/check_ci_discipline.py::SCHEDULE_ALLOW` gains the lane with its rationale, so the schedule
  gate (#2701) describes reality in both directions instead of red-flagging the new clock.
- The `monitor` job already carries `timeout-minutes: 15`, so the scheduled-job ceiling rule (#2317)
  is satisfied without a change.

## Status

Gates run before push: `pytest tests/test_bot_pipeline_isolation.py tests/test_workflows_valid.py
tests/test_check_zero_job_pending.py -q`, `make -s check-workflows`, `make -s check-ci-discipline`,
`make -s check-docs`, `make openspec-validate NAME=zero-job-pending-clock`, `make lane-preflight`.
The cadence itself is verified after merge, on the live `main` run list.
