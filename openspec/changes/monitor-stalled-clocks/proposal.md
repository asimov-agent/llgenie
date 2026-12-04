## Why

`make ci-monitor` reports `MONITOR-OK` while an allow-listed `schedule:` lane silently stops firing. Measured 2026-12-04T04:50Z: the `zero-job-pending` clock (`cron: 11 */2 * * *`) landed on main 2026-12-03T12:47Z via PR #5054, yet workflow `403822620` has no `schedule`-event run at all — its 54 runs are all `workflow_run`, newest 2026-11-15T09:58Z, ~7 cron ticks after the clock merged. The monitor only looks at completed *red* main runs, so a lane that never runs is invisible: a battery that never ran verifies nothing (the precedent is the post-merge live check, AGENTS "Post-merge live verification").

## What Changes

- `scripts/ci_monitor.py` gains stalled-clock detection: every workflow file under `.github/workflows/` that carries `on: schedule:` is expected to have a completed run within twice its cron interval (minimum 3 h grace).
- A lane whose newest completed run is older than that grace — or that has never run — emits a byte-stable incident line: `CLOCK-STALL workflow=<file> cron=<expr> last_run=<id|none>`.
- `CLOCK-STALL` is an incident like the others: it changes the snapshot (waking the monitor agent), and `--triage` never routes it to the run-failure reactor (there is no red run to explain).
- No new make target: `ci-monitor` already wraps the script.

## Out of scope / Not covered

- The GitHub-side root cause of why a newly added schedule does not fire (external scheduler behaviour) — filed as its own issue.
