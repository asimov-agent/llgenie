# Tasks: acceptance-measured-head-3359

- [x] 1. Add `MEASURED_AT` / `_measured_heads()` in `scripts/check_pr_acceptance.py` and use the
      measured clause (not every hex token) in the no-run `tick-stale-head-unflagged` branch.
- [x] 2. Keep the current-head and verified-ancestor cases green and the non-ancestor case red
      with the measured sha named in the finding; leave the historical shape and run-cited path
      unchanged.
- [x] 3. Add four behaviour tests in `tests/test_check_pr_acceptance.py`, including the
      measured-clause negative control; run the pre-fix script (2 failed) and restore (95 passed).
- [x] 4. Run the in-lane gates (`check-workflows`, `check-docs`, `openspec-tasks-check`,
      `openspec-validate`, `check-pr-hygiene`) and record the commands and rc values in the PR.
