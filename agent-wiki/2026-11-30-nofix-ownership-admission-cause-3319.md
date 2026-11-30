# 2026-11-30 — no-fix coverage, deferred scan red and finding ownership (#3319)

## What was measured and changed

Base: freshly fetched canonical `origin/main@fc04919b1a871115fed5d74dfab367609c4a5d37` (branch
`agent/issue-3319-security-gaps`, worktree `$HOME/.hermes/kanban/workspaces/t_83b52a23/tree`;
`AGENTS.md` 1602 lines / 109563 bytes / sha256 `24a4d602…` re-read in full before the first edit).
The daily artifact of run `46265048503` at sha `a708c909c6fb4546dd028b6fc319fcb6a1a71d6e`
(`image-agent.trivy.json`, digest `sha256:0b9f9082…d164c7`) was downloaded again with
`gh run download`: 467 advisories, 175 HIGH, **87 HIGH with no fixed version** (87 unique
advisory+package pairs) — measured with the repository's own `si.nofix_findings()`.

- **Coverage (AC1).** `scripts/security_issues.py::issue_findings` no longer drops a finding just
  because `require_fix=true`: no-fix advisories are tracked under `no-fix-available`, never
  `auto-fixable`; `set_labels()` strips a stale `auto-fixable`. `make security-nofix-rollup`
  filed #3456 with all 87 rows, each naming the image digest and owner file
  `containers/agent/Dockerfile`. `SECURITY_REPORTS=<run dir> make security-bumps-plan` lists 75
  fixed-version pairs and ZERO of the 87 no-fix pairs; `scripts/security_bumps.py` and the policy
  VALUES are untouched.
- **Admission gate (AC2).** `.github/workflows/security-scan.yml` captures
  `make security-scan-images` as `id: images` + `continue-on-error: true`; the LAST step also
  runs on `steps.images.outcome == 'failure'`, prints `scan-step-failed` with
  `github.run_id`/`github.job` and keeps `finding-red` for a gated finding. `make check-security-scan`
  rc=0; a simulated images failure still reaches issue filing, bump plan, SARIF and SBOM steps and
  leaves the LAST step as the sole red.
- **Finding ownership (AC3/AC4).** `security_bot.select()` skips `component:container` issues it
  cannot place and names them; #3455 is the republish vehicle. `make security-findings-ownership`
  observed 75 OPEN `severity:high` findings with zero comments/PR/milestone, claimed all 75 with
  the vehicle and owner file, then re-measured **0 orphans**. #2829 carries the explicit claim and
  names #3455.

Negative controls: `tests/test_security_coverage_ownership_3319.py` (6 tests) FAILS on the pre-fix
tree at `fc04919b1` (6 failed, measured before edits) and PASSES after the fix (56 related tests
pass overall). No gate was weakened: `fail_on=['critical','high']`, `pr_fail_on=[]`,
`enforce_events=[schedule,workflow_dispatch]`, `require_fix=true` are unchanged; no allowlist edit,
no `require_fix: false`, no inline scanner carve, no push to main, no merge, no worktree prune.

## Decision

The fixes live in the repository; the scanner was not re-run as a substitute for a fix, and #2967
remains the owner of the syft registry-index root cause. Implementation follows the normal queue
and this PR does not review or push any other lane's branch.

## Record

Vehicle: #3455. No-fix rollup: #3456. Refs: #3319, #2967, #738. The START/FINISH comments on
#3319 and the PR carry the same commands, sha and counts.
