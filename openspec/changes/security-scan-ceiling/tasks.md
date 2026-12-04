# Tasks

- [x] Read the measured ceiling failure from the lane's own runs: run `47270596227` job graph (steps
  1-9 done, 10 failed, 11 skipped, 12 in progress at the kill, 13-17 never started), run
  `46758350349` duration, and the 1-of-30 success rate of workflow `398132862`.
- [x] Raise `.github/workflows/security-scan.yml`'s `scan` job to `timeout-minutes: 120` with the
  measured runs named in the comment. Verified: `grep -n 'timeout-minutes' .github/workflows/security-scan.yml`.
- [x] Bound every `gh` call in `scripts/security_issues.py` with `GH_CALL_TIMEOUT` (60 s,
  `SECURITY_ISSUE_CALL_TIMEOUT`-overridable), exiting loudly on a stalled call. Verified: the two
  new tests in `tests/test_security_issues.py`.
- [x] Add `check_security_scan_ceiling()` to `scripts/check_workflows.py`, wire it into
  `findings()` and the OK render line. Verified: `make -s check-workflows` rc=0 and the OK line names
  the 120-minute ceiling.
- [x] Tests: five ceiling cases in `tests/test_workflows_valid.py` (60 rejected, 120 accepted, no
  ceiling rejected, shipped lane clean, OK-line claim) and two timeout cases in
  `tests/test_security_issues.py`. Verified: `pytest tests/test_workflows_valid.py
  tests/test_security_issues.py -q` → 89 passed, rc=0.
- [x] Docs trio keyed to #5892: `agent-wiki/2026-12-04-security-scan-ceiling-5892.md`,
  `docs/changes.d/2026-12-04-security-scan-ceiling-5892.md`, `make -s changes-index`. Verified:
  `make -s check-docs` rc=0.
- [x] `make -s openspec-validate NAME=security-scan-ceiling` rc=0.
