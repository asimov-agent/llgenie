## ADDED Requirements

### Requirement: the grype structural floor equals the committed pin
`SCANNER_BASELINE["grype"]` SHALL equal the grype version recorded in `containers/scanners/digests.json` and the `ARG GRYPE_VERSION` in `containers/scanners/grype/Dockerfile`. At the fixing head this value SHALL be `0.122.1-r0`; the structural gate SHALL NOT treat a one-release regression (`0.121.3-r2`) as current.

#### Scenario: a one-release grype regression is named and red
- **WHEN** `scripts.security_scan.digests` reports `grype.version = "0.121.3-r2"` and `check()` runs against `SCANNER_BASELINE["grype"] = "0.122.1-r0"`
- **THEN** `check()` returns 1 and the problem line names the `grype` tool and the regressed version, and no policy field, floor or allowlist is changed to make the correct pin pass

#### Scenario: the correct pin stays green
- **WHEN** the recorded grype version equals the baseline and the Dockerfile ARG
- **THEN** `check()` returns 0 and reports all pinned scanner refs

### Requirement: the coherence test covers the whole baseline roster by subset
The committed-tree coherence test SHALL iterate every tool in `SCANNER_BASELINE` (a subset check, not a hardcoded per-tool list) and assert that the recorded version equals the declared baseline and that the tool's Dockerfile pins that version. Adding a new scanner to `SCANNER_BASELINE` SHALL NOT require editing the test.

#### Scenario: every declared baseline tool is coherent at the fixing head
- **WHEN** the test reads `SCANNER_BASELINE` and `containers/scanners/digests.json` at the fixing head
- **THEN** the set of tested tools is a superset of `SCANNER_BASELINE.keys()` and each tool's recorded version, baseline value and Dockerfile `ARG` agree

#### Scenario: a new scanner needs no test edit
- **WHEN** a new entry is added to `SCANNER_BASELINE` with matching digests and Dockerfile ARG
- **THEN** the existing test passes unchanged, proving the roster check is a subset rather than an equality against a frozen list

### Requirement: no weakening of the gate or its policy data
The fix SHALL change only the stale baseline constant and its tests. `data/security-policy.json` (`fail_on`, `issue_severities`, `require_fix`), `RULES_BASELINE_DAYS`, `WOLFI_INDEX_URL`, every allowlist, the scanner rule pack and every inline `# nosemgrep:` carve SHALL remain byte-identical to the base commit.

#### Scenario: policy and floors are unchanged
- **WHEN** the fixing head is diffed against the base commit
- **THEN** the only code changes are in `scripts/security_scan.py` and `tests/test_security_scan.py`, plus the OpenSpec/record files, with no policy, severity, floor, allowlist, rule-pack or suppression edit
