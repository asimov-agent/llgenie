# Tasks: grype-baseline-coherence-3291

## 1. Change and issue
- [x] 1.1 Open the OpenSpec change (proposal, spec delta, tasks) before any code, referencing issue #3291 and the measured fresh base `a560253b4f`.

## 2. Regression test first (must RED on the pre-fix tree)
- [x] 2.1 Add a negative control to `tests/test_security_scan.py` that monkeypatches `scripts.security_scan.digests` to report grype `0.121.3-r2` (one release back) and proves the real `check()` returns 1 naming grype and the version; prove it RED against the pre-fix baseline.
- [x] 2.2 Generalize `test_committed_syft_entry_sits_on_the_declared_baseline()` into a roster-wide subset check over `SCANNER_BASELINE.keys()` — recorded version == baseline and Dockerfile `ARG` match for every tool, with no hardcoded per-tool list.

## 3. Implementation
- [x] 3.1 Bump `SCANNER_BASELINE["grype"]` in `scripts/security_scan.py` from `0.121.3-r2` to `0.122.1-r0` so the floor equals the pin and Dockerfile ARG.
- [x] 3.2 Leave policy data, severity sets, `fail_on`, `require_fix`, `RULES_BASELINE_DAYS`, the recency floor, allowlists, the rule pack and all inline carves untouched.

## 4. Gates and record
- [x] 4.1 Focused pytest green at the fixing head (`tests/test_security_scan.py`) and `make check-security-scan` green; prove the pre-fix control was rc=0 on the regression and the fixed control is rc=1 naming the version.
- [x] 4.2 `make openspec-validate NAME=grype-baseline-coherence-3291` green, plus `make check-docs check-wiring lint` green at the fixing head.
- [x] 4.3 Land the `agent-wiki/` note + `docs/changes.d/` fragment and re-render `CHANGES.md`; `make bot-preflight` + `make lane-preflight` green on the committed tree.
- [x] 4.4 Push the branch, open one ready-for-review PR closing #3291, tick the issue acceptance criteria with the measured evidence, and report the head sha and gate results on the issue and to the board.
