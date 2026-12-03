# Queued-run alarm now reads the `pending` status (#5037, PR #PR)

## What was verified

`scripts/queued_run_alarm.py` fetched runs for `queued` and `in_progress` only, so a dispatch GitHub
reports as `pending` was never scanned. Measured 2026-12-03 at `origin/main` head `9ba8435c723f`:
`gh run list --repo asimov-agent/llgenie --status queued --limit 100` returns 2 rows,
`--status pending --limit 100` returns 40 (issue #5037, the same vocabulary gap #5036 closed for
`scripts/check_zero_job_pending.py`).

## Key decisions

- Both scan loops (`stuck_jobs`, `squat_runs`) now read `queued`, `pending` and `in_progress`,
  deduped by run id.
- The squat classifier gained the #1704 discriminator: a `queued`/`pending` row whose
  `(workflow, headBranch)` pair is held by an `in_progress` run of the same workflow is queue
  backlog (the engine-build matrix, #917), not a squat.
- `main()` prints a scan summary (runs scanned, queue-behind, orphan, expired, ghost, retired)
  before the verdict so a green run is evidence rather than silence.
- Ghost/retired rows stay named, never counted; the alarm still never cancels a run.

## Status

Gates green at the shipping head: `python3 -m pytest tests/test_queued_run_alarm.py` (35 passed),
`make -s lint`, `make -s check-docs`, `make openspec-validate NAME=queued-run-alarm-pending-status`,
`make -s check-queued-run-alarm`.
