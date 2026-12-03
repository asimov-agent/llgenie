# Tasks: zero-job-pending-status-coverage

- [x] `zero_job_pending_runs` fetches `queued`, `pending` and `in_progress`, deduped by run id
- [x] The #1704 queued-behind skip covers `pending` as well as `queued`
- [x] The module docstring names the status vocabulary and the #5036 measurement
- [x] `tests/test_check_zero_job_pending.py` gains: pending + free group → flagged; pending behind an
      in_progress sibling → skipped; a run surfaced twice → classified once
- [x] `docs/BOTS.md` describes the monitor's status coverage
- [x] `agent-wiki/` note + `docs/changes.d/` fragment reference issue #5036 and the PR
- [x] Verify before push: `make -s lint`, `make -s check-wiring`, `make -s check-docs`,
      `make -s check-issue-bodies`, `make openspec-validate NAME=zero-job-pending-status-coverage`
      and `python3 -m pytest tests/test_check_zero_job_pending.py` all rc=0
