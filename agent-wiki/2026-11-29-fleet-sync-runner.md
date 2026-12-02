# 2026-11-29 — fleet sync runner (issue #3365)

## What was verified

- `scripts/fleet_sync_tick.py --runner` fast-forwards a clean fleet clone and leaves a dirty one, covered by `tests/test_fleet_sync_tick.py`.
- The runner calls the same `run` path with profile sync and with `do_script` false, so the host cron copies of the script are not replaced.
- `.github/workflows/fleet-sync-runner.yml` runs `make fleet-sync-tick-runner` on `workflow_dispatch` only — no `on.schedule:` clock, per the CI-discipline allowlist (issue #2701).

## Decision

The host cron remains the job that installs `scripts/fleet_sync_tick.py` onto `~/.hermes`. The runner repeats the checkout and profile sync only, and is dispatched by a human or the host rather than scheduled: only allow-listed lanes carry a cron (issue #2701).
