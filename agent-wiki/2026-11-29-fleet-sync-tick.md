# 2026-11-29 — fleet sync tick (issue #3361)

## What was verified

- `scripts/fleet_sync_tick.py` fast-forwards a clean behind clone and leaves a dirty one, including an untracked file, covered by `tests/test_fleet_sync_tick.py`.
- Profile sync goes through `scripts/agent_profile_sync.py` with no `--force`, so a truncated tree or a newer live file is refused by the existing gate.
- The host cron runs the installed copy of that same file. `make fleet-sync-tick-install` is the copy. Each tick replaces the host copies from the clone when the file is on that tree, and until then from the `origin/ci/fleet-sync-tick` blob, so the host runs the repo file.

## Decision

The fleet checkout `~/repository/git/llgenie` is not reset when it is dirty. The clean monitor clone is the source the profiles sync from.
