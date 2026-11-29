# Semgrep refresh re-pin must satisfy check-docs (issue #3295)

## Measured defect

At canonical `origin/main` `938e027faf5daf9c500b6fcff5a2912f7718996a` (fetched 2026-11-29), and at the issue's base `a560253b4f`, the scheduled refresh run `43721534263` captured a new 1073-rule pack (`rules_sha=38d0935ccd57d19884d307859433939cefc9492ac71d0ddeed863e289bf04312`, `rules_captured_at=2026-11-15`) but re-pin PR #2711 (`568ceb93`, CLOSED, `mergedAt: null`) never landed. Scope run `43721616086`, job `132834680755`, step `make check-docs` printed `[check-docs] ERROR: change->note: this branch changes containers/scanners/digests.json (+1 more) but adds no agent-wiki/<stem>.md note`. The workflow staged only the two pack files; every refresh is a behavioural change the docs gate must reject.

## Fix

- `scripts/semgrep_rules.py::docs` writes `agent-wiki/<captured>-semgrep-rules-refresh.md`, its `docs/changes.d/<stem>.md` row and `containers/scanners/semgrep/refresh-attempts.json`. The stem is the capture date, so a same-day re-capture updates in place.
- `mk/security.mk` gains `semgrep-rules-refresh-docs` (runs the docs command and `make changes-index`); the workflow calls it only when the pack changed and stages the note, row, rendered `CHANGES.md`, attempt record and both pack files. `make check-docs` runs on the COMMITTED re-pin tree before the push — the gate is satisfied, not carved.
- `scripts/security_scan.py::refresh_attempt_problems` names a recorded capture whose `attempted_at` is newer than the committed `rules_captured_at` and whose sha is not committed, while it is younger than `RULES_BASELINE_DAYS = 30`. A negative control doctors the record and reds; restoring it greens. An older discarded attempt is the recency gate's job; a tree without a record is not a finding.
- Re-capture through the pinned image: `rules_sha=801eaa526c37df1586d8336267542823956fac7805e5ed287e33637c4f72ef9c` equals `sha256(default.yml)`, `rules_captured_at=2026-11-29`, `rules_count=1073`.

- `tests/test_security_scan_admission_gate.py::from _check_at` isolates `REFRESH_ATTEMPTS` alongside `DIGESTS` so the new gate reads a temporary, empty record instead of the repo's real 2026-11-15 attempt; the #3256 fresh/aged cases measure the recency gate only. No threshold or gate logic changes.

`RULES_BASELINE_DAYS`, `data/security-policy.json`, every allowlist, pinned scanner digests and inline `# nosemgrep` carves are unchanged. No docs-gate carve, no `docs-exceptions.json` entry, no `continue-on-error` on `check-docs`. The scheduled workflow opens/updates `chore/semgrep-rules-refresh` and never merges it.

Refs: issue #3295 (this fix), issue #2283 (original refresh path), issue #1123 (change→note gate), run `43721534263` / scope run `43721616086`.
