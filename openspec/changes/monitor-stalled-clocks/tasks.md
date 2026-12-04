## Tasks

- [x] Implement `scheduled_lanes()` (parse `.github/workflows/*.yml` for `on: schedule:` crons) and `cron_interval_hours()` in `scripts/ci_monitor.py`
- [x] Add the `schedule_runs(workflow_file)` read to the `Fetch` seam and the `CLOCK-STALL` incident line to `snapshot_lines`/`build_snapshot`
- [x] Keep `--triage` routing incident-only (MAIN-RED/PR-CHECKS): a CLOCK-STALL routes nothing
- [x] Add unit tests to `tests/test_ci_monitor.py` covering interval parsing, stall firing, never-ran lanes, grace pass, byte-stability, and no-triage-routing
- [x] Prove the live board: `make -s ci-monitor` names `zero-job-pending.yml` as a CLOCK-STALL (rc=0)
- [x] Write the docs trio (agent-wiki entry + `docs/changes.d` row + `make changes-index`) and pass `make check-docs`, `make openspec-validate NAME=monitor-stalled-clocks`, `make lint`
