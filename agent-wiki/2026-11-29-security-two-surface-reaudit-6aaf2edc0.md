# Security own-domain two-surface re-audit at `6aaf2edc0` (audit home #1245)

## Change

The security lane's empty-queue own-domain pass was measured at freshly fetched canonical
`origin/main=6aaf2edc074640bcd4de66a44de4ae251561b24f` (`ci(claim-reader): scope the --repo
exemption to the probe's own call (#3317)`), in a clean worktree cut from that tip with
`git worktree add -b docs/1245-security-reaudit-6aaf2edc0 … origin/main`. `AGENTS.md` there is
1602 lines / 109563 bytes, sha256 `24a4d602809cd829fac8c214f963ed95b79754e09cf3f53a200ae8d6c0a48280`.
This record changes only documentation: no scanner image, policy, workflow, gate, pin or product
file changed. Dispatch anchor #3319 and audit home #1245 are both left as they are.

The dispatch's stated sha `05d98213f` is exactly one commit behind this tip:
`git rev-list --count 05d98213f..origin/main` = 1, and that commit plus its parent
(`05d98213f docs(security): record four-surface audit at ec1bfbbea (#3322)`) are docs-only, so the
scanned and pinned trees are byte-identical across the delta. Measured at the fresher tip per the
fresh-upstream rule.

## What was enumerated (command, population, result)

1. **Scan coverage (vulnerability classes)** — `grep -nE 'SOURCE[[:space:]]*=' scripts/security_scan.py`
   → 3 non-package actionable sources carry a live constant (`trivy-secret`, `trivy-misconfig`,
   `semgrep`) plus package sources trivy/grype and the syft SBOM; `grep -n 'require_fix'`
   `scripts/security_issues.py:135-138` re-verifies the secret/SAST/misconfig carve-outs (#1283,
   #1554, #2234) are still present — a no-fix secret, semgrep finding or IaC misconfig still
   reaches the tracker. The no-fixed-version *package* advisory gap (`data/security-policy.json`
   `require_fix=true` dropping no-fix trivy/grype advisories) is still live and is owned by the
   already-filed #3319 — not re-filed. `gh run list --workflow security-scan.yml` → latest run
   `46265048503` @`a708c909`, so no scan has executed on this tip; a merged-fix scan claim is not
   made here. Admission-gate attempt-record gap (#3321, `changed`-gated docs/commit steps in
   `.github/workflows/semgrep-rules-refresh.yml:114-185`) re-verified still present — not re-filed.
   No new coverage class.

2. **Dependency-pin validity (the #1252/#1262 unsat-pin class)** —
   `grep -rhoE 'uses:[[:space:]]*[^ ]+/[^@]+@[0-9a-f]{40}' .github/workflows/ | sort -u | wc -l`
   → 8 unique action SHA pins (a legitimate addition of `github/codeql-action/upload-sarif`
   over the prior audit's 7 — subset check, not equality); each resolved via
   `gh api repos/<owner>/<repo>/commits/<sha>` → `resolved=8 unresolved=0`.
   `python3 scripts/engine_pins.py check` → `[engine-pins] OK: 6 engine pin(s) inventoried and
   (where scanned) in the SBOM`, rc=0. `uv pip compile tools/requirements.in --python-version 3.11`
   and `uv pip compile tools/requirements-dev.in tools/requirements.txt --python-version 3.11`
   both rc=0 — no pin is silently unsatisfiable. `python3 scripts/check_gitleaks_pin.py check`
   → gitleaks digest `sha256:c00b6bd0…` consistent across `secret_scan.py`, every resolved makefile
   and the self-test, no bare tag. Scanner tag `syft:1844da087d23` is the known owner-blocked
   #2967 case, not a new finding. No new pin finding.

3. **Admission gates** — `make check-security-scan check-security-issues check-security-bot
   check-security-bumps` → all rc=0: `4 pinned scanner refs`, `9 labels`,
   `container findings are refused, not guessed`, `every compiled pin at or above its floor`.
   No gate was weakened: `fail_on=[critical,high]`, `pr_fail_on=[]`,
   `enforce_events=[schedule,workflow_dispatch]`, `require_fix=true` all unchanged.

## Result

`security re-audited at 6aaf2edc074640bcd4de66a44de4ae251561b24f, no new findings` —
counts: scan-coverage sources enumerated 3 actionable + 2 package + 1 SBOM (0 new gaps; 2
already-filed gaps re-verified live: #3319, #3321); dependency-pin validity 8/8 action pins
resolved, 6/6 engine pins in SBOM, 2/2 uv compiles rc=0, 1/1 gitleaks pin consistent (0 unsat
pins); admission gates 4/4 rc=0. The two open findings this pass re-verified stay with their
owners; this record neither closes nor re-files them. No PR was merged by this record, no scanner
image or policy was touched, and no worktree was pruned. The audit is one pass and does not loop.

## Technical

Anchor: `git fetch origin main` → `6aaf2edc074640bcd4de66a44de4ae251561b24f`; clean worktree at
that sha; `AGENTS.md` 1602 l / 109563 b / sha256 `24a4d6028…`. Count commands: action pins
`grep … .github/workflows/ | sort -u | wc -l` = 8 and the per-pin `gh api repos/…/commits/<sha>`
loop = 8/0; engine pins `python3 scripts/engine_pins.py check` = 6; uv compiles = 2 rc=0;
gitleaks `python3 scripts/check_gitleaks_pin.py check` = OK; four `make check-security-*` gates =
4 rc=0. No scanner, workflow, policy, gate or pin file changed by this audit. Ownership of the
two re-verified gaps remains with the implement queue via #3319 and #3321; this lane reports
scope only.
