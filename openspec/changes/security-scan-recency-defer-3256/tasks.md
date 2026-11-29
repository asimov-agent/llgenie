# Tasks: security-scan-recency-defer-3256

## 1. Change and issue
- [x] 1.1 Open the OpenSpec change (proposal, spec delta, tasks) before any code, referencing issue #3256 and the measured base `6e7300d7`.

## 2. Regression test first (must RED on the pre-fix workflow)
- [x] 2.1 Add `tests/test_security_scan_admission_gate.py`: real `scripts/security_scan.py::check()` with a frozen clock and a doctored/fresh `rules_captured_at`, plus evaluation of the workflow's own step `if:` conditions with a step-outcome map.
- [x] 2.2 Prove the aged-pack test FAILS against the pre-fix `.github/workflows/security-scan.yml` and the fresh-pack half passes; record the command and output.

## 3. Implementation
- [x] 3.1 Give the `make check-security-scan` step `id: structure` + `continue-on-error: true` with a comment naming #3256.
- [x] 3.2 Add `steps.structure.outcome == 'failure'` to the LAST step's condition and an `::error::` line naming the rule-recency problem and `make semgrep-rules-refresh`.
- [x] 3.3 Leave `make check-security-scan`, its other callers, `RULES_BASELINE_DAYS`, the policy and the rule pack untouched.

## 4. Gates and record
- [x] 4.1 `make test-unit` (or the pinned test image) green with the new regression pair.
- [x] 4.2 `make check-security-scan check-workflows check-wiring check-docs lint` green at the fixing head; `make openspec-validate NAME=security-scan-recency-defer-3256` green.
- [x] 4.3 Land the `agent-wiki/` note + `docs/changes.d/` fragment and re-render `CHANGES.md`; `make bot-preflight` + `make lane-preflight` green on the committed tree.
- [x] 4.4 Push the branch, open one ready-for-review PR closing #3256, and report the head sha and a fresh run id on the issue and to the board.
