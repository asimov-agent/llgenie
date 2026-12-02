# Tasks: monitor-no-checks-tolerance

- [x] 1. Add `is_no_checks_error` predicate in `scripts/ci_monitor.py` matching only gh's documented
      `no checks reported on the <branch> branch` stderr; import `ProcError` from `proc`.
- [x] 2. Use the predicate in `Fetch.pr_checks` to return `[]` for the documented exit and re-raise
      every other non-zero.
- [x] 3. Use the same predicate per PR in `fetch_incidents` so any Fetch seam raising the documented
      error contributes an empty check list while genuine errors still propagate.
- [x] 4. Add the two new regression tests in `tests/test_ci_monitor.py` with `# Given` / `# When` /
      `# Then` markers, and confirm `test_fetch_failure_line` still covers a genuine failure.
- [x] 5. Verify with real output: `make -s test-unit` green, `make lint`, `make check-docs`,
      `make openspec-validate NAME=monitor-no-checks-tolerance` rc=0.
