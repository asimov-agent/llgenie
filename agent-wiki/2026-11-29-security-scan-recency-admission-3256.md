# 2026-11-29 — a stale rule pack no longer kills the daily scan before it files (#3256)

Measured at canonical `origin/main` `6e7300d7b50b11ac9650b5266d3970bdd9a6f31e`: the daily
`.github/workflows/security-scan.yml` ran `make check-security-scan` as an early hard step, while
the same gate enforces the 30-day semgrep rule-pack recency floor (`RULES_BASELINE_DAYS`, issue
#2283). With `rules_captured_at = 2026-11-08`, replaying `scripts/security_scan.py::check()` at a
frozen 2026-12-10 returned rc=1 with the 32-day recency problem; on that run the early step would
exit 1 before `security-scan-all`, `security-verdict`, `security-issues`, `security-bumps`, the
SARIF upload or the artifact step, so a stale pack would silently drop the day's advisories and
bump PR. This is the #779 "gate before report" defect, already fixed at the verdict (#738) and
scanner-freshness (#2709) captures.

The daily job now captures that step as `id: structure` with `continue-on-error: true`. The LAST
step's condition ORs `steps.structure.outcome == 'failure'` with the verdict and freshness
outcomes, and prints an `::error::` line naming the recency floor and `make semgrep-rules-refresh`
before `exit 1`. Nothing above the reports changes: `make check-security-scan` still exits 1 for
the refresh and bot callers, `RULES_BASELINE_DAYS` stays 30, and the policy, digests, rule pack and
scanner pins are byte-identical to the base.

`tests/test_security_scan_admission_gate.py` is the regression pair. It drives the real `check()`
with a frozen clock over a doctored and a fresh `rules_captured_at`, then evaluates the workflow's
own step `if:` expressions against the resulting outcomes. Against the pre-fix workflow the aged
case failed (`id: structure` absent); at the fix head the aged case reaches every reporting step
and reds only at the LAST step, and the fresh case is green. Focused run at the fix head:
`2 passed` under `llgenie/test:latest`; the full gate record is in issue #3256.
