## Why

`make check-queued-run-alarm` scans this repo's runs for a job that has been queued without ever
starting, but its run-list fetch iterates only `queued` and `in_progress`
(`scripts/queued_run_alarm.py:100` and `:295`). GitHub spells a dispatch that has not started
`pending`, so those rows are never read. Measured 2026-12-03 at `origin/main` head
`9ba8435c723f`: `--status queued` returns 2 rows, `--status pending` returns 40
(issue #5037; the identical gap for `scripts/check_zero_job_pending.py` was closed by issue #5036).

## What Changes

- Both scan loops of `scripts/queued_run_alarm.py` read every non-terminal status GitHub emits
  (`queued`, `pending`, `in_progress`), deduped by run id.
- The squat classifier keeps a run queued-behind benign: a `queued`/`pending` row whose
  `(workflow, headBranch)` pair is held by an `in_progress` sibling of the same workflow is queue
  backlog (#1704), not a squat, and is not counted as an orphan.
- `main()` prints a scan summary before the verdict - runs read, rows behind a sibling, orphans,
  expired, ghosts, retired - so a green run of the gate is auditable against the board.
- Tests cover a `pending` row that alarms, a `pending` row behind a sibling that does not, and the
  counts line.

## Impact

- Affected specs: `queued-run-alarm` (modified: status coverage of the run scan)
- Affected code: `scripts/queued_run_alarm.py`, `tests/test_queued_run_alarm.py`, `docs/BOTS.md`,
  `agent-wiki/2026-12-03-queued-run-alarm-pending-status.md`
