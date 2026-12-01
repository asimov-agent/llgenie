# 2026-11-29 — sweeper stay enabled (issue #3372)

## What was verified

- `scripts/check_cron_drift.py` exits 1 with `PAUSED 71c5192ebdba` when that job's prompt matches and `enabled` is false, covered by `tests/test_check_cron_drift.py`.
- `scripts/cron_sweeper_resume.py` returns only a paused sweeper id and ignores a paused job that is not one of the two sweepers, covered by `tests/test_cron_sweeper_resume.py`.

## Decision

The host resume of `db0a3e1a3d7c` and `71c5192ebdba` is the live act. This change is the repo gate so a later pause is visible to `make check-cron-drift` and reversible with `make cron-sweepers-resume`.
