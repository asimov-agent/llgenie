## ADDED Requirements

### Requirement: a stale rule pack is captured, not fatal, in the daily security scan
The daily `security-scan.yml` SHALL run `make check-security-scan` with `id: structure` and `continue-on-error: true`. When that gate exits 1 because the committed semgrep rule pack is older than `RULES_BASELINE_DAYS`, the job SHALL continue to every reporting step (`security-scan-all`, `security-scan-images`, `security-scan-fixture`, `security-verdict`, `security-issues`, `security-bumps`, SARIF upload, artifact upload) with their existing `if:` guards. The recency red SHALL be raised only by the LAST step, alongside the verdict and scanner-freshness outcomes.

#### Scenario: an aged pack defers the red to the last step
- **WHEN** `scripts/security_scan.py::check()` returns 1 for `rules_captured_at = 2026-11-08` at a shimmed date of 2026-12-10, and the workflow's step conditions are evaluated with `steps.structure.outcome = failure` and `verdict`/`freshness` successful
- **THEN** the structure step is marked `continue-on-error`, `security-issues` and `security-bumps` are reached, the LAST step is the only step that exits 1, and its `::error::` line names the rule-recency problem and `make semgrep-rules-refresh`

#### Scenario: a fresh pack raises no red
- **WHEN** the same gate returns 0 for a fresh `rules_captured_at` and all step outcomes are successful
- **THEN** the LAST step's condition is false, no `::error::` is emitted, and the job is green

### Requirement: the recency floor stays a hard gate for direct callers
`make check-security-scan` SHALL still exit 1 on a stale tree when invoked outside the daily workflow. `RULES_BASELINE_DAYS`, `data/security-policy.json`, `containers/scanners/digests.json` and the committed rule pack SHALL be byte-identical to the base commit.

#### Scenario: direct invocation still reds
- **WHEN** `scripts/security_scan.py::check()` is called on a doctored stale pack at a shimmed date
- **THEN** it returns 1 and prints the recency problem naming the 30-day baseline; no allowlist, severity set, `fail_on`, `require_fix` or rule pack is changed to make it pass
