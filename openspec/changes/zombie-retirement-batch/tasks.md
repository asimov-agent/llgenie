## Tasks

- [x] Replace the per-run retirement filing with a batch filing that reuses the open batch issue
- [x] Keep `zombie_retired_run_ids` reading run markers from the batch body (open and closed issues)
- [x] Register the producer in `scripts/issue_body.py::PRODUCERS`
- [x] Add unit tests: batch created once, appended once, already-recorded run files nothing
- [x] Update the module docstring and `docs/ARCHITECTURE.md` description of the retirement path
- [x] Record the lane in `agent-wiki/` and index it with `make changes-index`
- [x] Prove it before push: `pytest tests/test_check_zero_job_pending.py -q` rc=0, `make openspec-validate NAME=zombie-retirement-batch` rc=0, `make lane-preflight` rc=0
