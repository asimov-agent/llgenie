# Tasks: published-cell-cadence-report

- [x] `last_measured`, `report_age`, `stale_reports` and `PUBLISH_RETENTION_DAYS` added to `scripts/security_scan.py` (verified: pytest tests/test_security_scan.py rc=0, 107 passed)
- [x] `coverage()` and `check_coverage()` print `LAST MEASURED` per cell and `STALE` with the age (verified: pytest tests/test_security_scan.py rc=0, 107 passed)
- [x] Four tests covering the four spec scenarios, including the workflow-pinned retention bound (verified: pytest tests/test_security_scan.py rc=0, 107 passed)
- [x] `make lint`, `make openspec-validate NAME=published-cell-cadence-report`, `make check-docs` run on the tree (verified at the head named in the PR body's proven clauses)
