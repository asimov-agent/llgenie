# A stopped clock is an incident: the monitor names stalled schedule lanes (issue #5070)

## What was verified

Read from the live board, not from a local run. On main `765c4b3ae25f08064b728e2c22fd81ba4427e26c`,
workflow `403822620` (`zero-job-pending`) has 54 runs, **all with event `workflow_run`, newest
2026-11-15T09:58Z** — although its `on: schedule: cron: "11 */2 * * *"` trigger merged
2026-12-03T12:47Z (PR #5054, commit `3ee76951f`). Seven cron ticks, zero scheduled runs. Before
this change `make -s ci-monitor` printed `MONITOR-OK` while that lane was dead: the snapshot only
reads RED main runs, so a lane that never runs is invisible.

After the change the same tick prints, first line:

```
CLOCK-STALL workflow=zero-job-pending.yml cron=11 */2 * * * last_run=43701802231
```

## Key decisions

- Lane discovery is local and deterministic: every workflow file containing `- cron: "<expr>"` is
  a lane, and the interval is derived from the cron (fixed weekday → 7 days, fixed day-of-month →
  30 days, `*/N` in the hour field → N hours, else 24 h).
- A lane is stalled when its newest completed run (whatever event) is older than **twice its
  interval**, with a 3 h floor — so a schedule error cannot scream on the very first tick.
- The line carries **no age or timestamp**: the snapshot must stay byte-stable between ticks,
  otherwise the monitor cron's hash-gate would wake the agent every tick with the same stall.
- `--triage` still routes only MAIN-RED and PR-CHECKS incidents; a CLOCK-STALL has no failed run
  to explain, so it is reported, not pumped (queue-pumping is forbidden by AGENTS). The GitHub-side
  root cause (why the merged trigger never fires) is tracked separately as issue #5071.

## Current status

Implemented in `scripts/ci_monitor.py` (`scheduled_lanes`, `cron_interval_hours`,
`clock_grace_hours`, `Fetch.schedule_runs`, `clock_stall_lines`); 38 tests in
`tests/test_ci_monitor.py` pass, including interval parsing, stall/fresh/never-ran cases,
byte-stability across ticks, and no-routing for stalls. The OpenSpec change is
`openspec/changes/monitor-stalled-clocks` (validated). Spec capability:
`ci-monitor-schedule-health`.
