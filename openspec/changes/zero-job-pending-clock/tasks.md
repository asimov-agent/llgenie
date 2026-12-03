# zero-job-pending-clock - tasks

- [x] `.github/workflows/zero-job-pending.yml` gains `schedule: - cron: "11 */2 * * *"`, keeps the `workflow_run` pairing on ci-frozen-reaper, and its header states the measured trigger surface
- [x] `scripts/check_ci_discipline.py::SCHEDULE_ALLOW` registers `zero-job-pending.yml` with its rationale
- [x] `agent-wiki/2026-12-03-zero-job-pending-clock.md` + `docs/changes.d/2026-12-03-zero-job-pending-clock.md` record the change and reference issue #5052
- [x] Verified before push: `pytest tests/test_bot_pipeline_isolation.py tests/test_workflows_valid.py tests/test_check_zero_job_pending.py -q` rc=0, `make -s check-workflows` rc=0, `make -s check-ci-discipline` rc=0, `make -s check-docs` rc=0, `make openspec-validate NAME=zero-job-pending-clock` rc=0, `make lane-preflight` rc=0
