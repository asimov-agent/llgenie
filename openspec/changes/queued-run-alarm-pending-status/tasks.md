# Tasks: queued-run-alarm-pending-status

- [x] Widen both run scans in `scripts/queued_run_alarm.py` to `queued`, `pending`, `in_progress` (deduped by run id)
- [x] Add the #1704 queue-behind discriminator to the squat classifier so a `queued`/`pending` row held by an `in_progress` sibling of the same workflow+branch is not an orphan
- [x] Print the scan summary (runs scanned, queued-behind, orphan, expired, ghost, retired) before the verdict in `main()`
- [x] Extend `tests/test_queued_run_alarm.py`: pending row alarms, pending row behind a sibling does not, run surfaced by two filters counted once, counts line asserted
- [x] Docs trio: `agent-wiki/2026-12-03-queued-run-alarm-pending-status.md` + `docs/changes.d/` fragment + `make changes-index` row; note the status coverage in `docs/BOTS.md`
- [x] Verify the gates at the head that ships: `make -s lint`, `make -s check-docs`, `make -s check-issue-bodies`, `make openspec-validate NAME=queued-run-alarm-pending-status`, `python3 -m pytest tests/test_queued_run_alarm.py`, `make -s check-queued-run-alarm`
