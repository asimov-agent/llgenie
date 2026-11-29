# 2026-11-29 — fleet sync tick (issue #3361)

## What was verified

- `scripts/fleet_sync_tick.py` fast-forwards a behind clone that has only untracked files, and leaves a tracked edit, covered by `tests/test_fleet_sync_tick.py`. An untracked path the incoming tree would overwrite is left in place.
- Profile sync goes through `scripts/agent_profile_sync.py` with no `--force`, so a truncated tree or a newer live file is refused by the existing gate.
- The host cron runs the installed copy of that same file. `make fleet-sync-tick-install` is the copy. Each tick replaces the host copies from the clone when the file is on that tree, and until then from the `origin/ci/fleet-sync-tick` blob, so the host runs the repo file.

## Decision

The fleet checkout `~/repository/git/llgenie` is not reset when it has tracked edits. Untracked files stay, and they do not keep the checkout behind `origin/main`. The clean monitor clone is the source the profiles sync from.
