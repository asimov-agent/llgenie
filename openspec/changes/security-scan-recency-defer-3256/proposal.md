# Defer the semgrep rule-recency red to the daily scan's LAST step (issue #3256)

## Why

Measured at canonical `origin/main` `6e7300d7b50b11ac9650b5266d3970bdd9a6f31e` (fetched 2026-11-29): `containers/scanners/digests.json` records `semgrep.rules_captured_at = 2026-11-08`, `scripts/security_scan.py::RULES_BASELINE_DAYS = 30`, and `.github/workflows/security-scan.yml` runs `make check-security-scan` as an early hard step (`run: make check-security-scan`, no `id:`, no `continue-on-error:`). Replaying `scripts/security_scan.py::check()` with a shimmed date gives rc=0 at 2026-11-29 and rc=1 at 2026-12-10 with the recency problem. On that December run the early step exits 1, so `security-scan-all`, `security-scan-images`, `security-scan-fixture`, `security-verdict`, `security-issues`, `security-bumps`, the SARIF upload and the artifact step are all skipped: a stale rule pack silences the day's CVE findings and its bump PR. That is the #779 "gate before report" defect, fixed at the verdict (#738) and scanner-freshness (#2709) steps but still live at this third gate (#2315 introduced it).

## What Changes

1. `.github/workflows/security-scan.yml`: give the `make check-security-scan` step `id: structure` and `continue-on-error: true`, with a comment explaining that the recency red is captured here and raised only by the LAST step (the same seam as `verdict` and `freshness`).
2. The LAST step's `if:` gains `steps.structure.outcome == 'failure'`, and its script prints an `::error::` line naming the rule-recency problem and the refresh door `make semgrep-rules-refresh` before `exit 1`. The other two outcomes (`verdict`, `freshness`) are unchanged.
3. `tests/test_security_scan_admission_gate.py`: a regression pair that drives the REAL `scripts/security_scan.py::check()` at a shimmed date against a doctored and a fresh `rules_captured_at`, then evaluates the workflow's own step `if:` conditions. The aged case must show the structure outcome captured, every reporting step reached, and the LAST step as the sole red; the fresh case must show no red. Written and proven RED against the pre-fix workflow before the workflow edit lands.

`make check-security-scan` itself is unchanged and still exits 1 when called directly on a stale tree — the `semgrep-rules-refresh.yml` and security-bot callers keep gating. Only the daily pipeline defers the red.

## Impact

- Changed: `.github/workflows/security-scan.yml`, one new test module, the OpenSpec change, one `agent-wiki/` note and one `docs/changes.d/` fragment (with rendered `CHANGES.md`).
- Unchanged: `RULES_BASELINE_DAYS` (30), `containers/scanners/digests.json`, `data/security-policy.json`, `containers/scanners/semgrep/rules/default.yml`, every scanner image pin and every `if:` on the reporting steps.

Refs: issue #3256 (six-section finding, measured at `6e7300d7`); audit tracker #1245. Not covered: unrelated scanner changes and other lanes' PRs; no merge in this branch.
