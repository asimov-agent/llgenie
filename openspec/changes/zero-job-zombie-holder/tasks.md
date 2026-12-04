# Tasks

- [x] Replace the holder set in `scripts/check_zero_job_pending.py`: an `in_progress` sibling counts as a concurrency holder only when it has instantiated at least one job or is younger than the threshold (verified: `tests/test_check_zero_job_pending.py` 33 passed at head of this tree).
- [x] Cache the instantiated-job count per run id so the holder test reuses the run's own job read (verified: `test_the_holder_test_reads_each_run_once` — stub records `["1", "2"]`, not `["1", "1", "2"]`).
- [x] Report the zombie holders that were looked through, so a green verdict names what was blocking the queue (verified: the verdict line `3 in_progress run(s) instantiated ZERO jobs and were looked through as holders`).
- [x] Extend `tests/test_check_zero_job_pending.py` with: queued-behind-a-real-holder is benign; queued-behind-a-fresh-zero-job-sibling is benign (#1704 preserved); queued-behind-a-frozen-zero-job-zombie is stranded; the zombie itself is stranded; one job read per run id.
- [x] Negative control: replay the measured 2026-12-04 storm snapshot against `origin/main` (4 queued-behind, 3 stranded) and against this tree (0 queued-behind, 7 stranded, 3 holders named).
- [x] Docs trio: `agent-wiki/2026-12-04-zero-job-zombie-holder-5889.md`, matching `docs/changes.d/` row, `make changes-index`, `make check-docs`.
- [x] Gate replay on this tree: `make -s check-zero-job-pending MINUTES=30` rc=0, `make lint` OK, `make check-workflows` OK, `make openspec-validate NAME=zero-job-zombie-holder` OK, `make openspec-tasks-check` OK.
