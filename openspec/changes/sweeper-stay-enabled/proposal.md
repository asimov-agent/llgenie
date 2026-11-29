# Change: a paused auto-merge or auto-rebase sweeper fails the host drift gate

## Why

The two planner jobs that rebase open pull requests and merge the green ones can sit `paused` while `make check-cron-drift` stays green, because that gate compares prompts only. From 2026-11-14 to 2026-11-29 that is what the host did.

## What Changes

- `scripts/check_cron_drift.py` also fails when `db0a3e1a3d7c` or `71c5192ebdba` has `enabled` false or `state` `paused`.
- `make cron-sweepers-resume` resumes exactly those two ids when they are paused.
