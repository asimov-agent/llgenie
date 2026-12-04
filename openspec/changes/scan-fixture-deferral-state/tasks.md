# Tasks

- [x] Read the failing step's log from run `47270596227` (lines 452-476 of `gh run view --log`) and
  confirm the ref is a locally-built deferral the registry has no index for.
- [x] Key the deferral record to the run: `RUN_STATE_DIR` + `deferral_state()` in
  `scripts/security_scan.py`. Verified: the two new tests in `tests/test_security_scan.py`.
- [x] Name the shared state in the failing recipe (`mk/security.mk`, `security-scan-fixture`).
  Verified: `grep -n SCANNER_STATE_DIR mk/security.mk`.
- [x] Update the three existing test sites that monkeypatched `DEFERRAL_STATE`. Verified:
  `pytest tests/test_security_scan.py -q` → 113 passed, rc=0.
- [x] Docs trio keyed to #5893: `agent-wiki/2026-12-04-scan-fixture-deferral-state-5893.md`,
  `docs/changes.d/2026-12-04-scan-fixture-deferral-state-5893.md`, `make -s changes-index`. Verified:
  `make -s check-docs` rc=0.
- [x] `make -s openspec-validate NAME=scan-fixture-deferral-state` rc=0 and
  `make -s lane-preflight` → `preflight: OK`.
