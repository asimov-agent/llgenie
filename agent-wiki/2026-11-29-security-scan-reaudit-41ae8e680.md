# Security own-domain re-audit at `41ae8e680` (audit home #1245)

## Change

The security lane's empty-queue own-domain audit was re-measured at freshly fetched canonical
`origin/main=41ae8e68002c1a14c06f5529047268f091362d3e` (`test(security): stop freezing the Syft pin in
the scanner-image real-tree test (#3302) (#3304)`). This is a measurement-and-record change: no scanner
image, policy, workflow, gate, pin or product code changed. Issue #1245 was already CLOSED/COMPLETED
when the pass ran and stays closed; this record does not reopen or re-close it.

Four commits landed since the preceding audit at `a560253b4`: `9d5517f43` (#3298), `938e027fa`
(#3299), `c33b1ed9e` (#3177) and `41ae8e680` (#3304). Three of those close findings that the
preceding audit recorded, so this pass re-verifies each closure against the tree instead of restating
the old OPEN state.

A measurement-method correction: the shared `$HOME/repository/git/llgenie` checkout carries another
lane's unstaged edits (a stale grype ref `ce32a3411abe` and baseline `0.121.3-r2`). Every value below
was read from git objects at `41ae8e680` or from a detached clean worktree cut from that sha, never
from that dirty tree.

## What was enumerated (command, population, result)

1. **Anchor and provenance** — `git fetch origin main`, `git rev-parse origin/main` →
   `41ae8e68002c1a14c06f5529047268f091362d3e`; `git worktree add --detach <tmp> origin/main` → HEAD
   `41ae8e68002c1a14c06f5529047268f091362d3e`. `git status --short` on the shared checkout is dirty;
   the clean worktree is the measurement surface.

2. **Scan coverage / vulnerability classes** — `git show 41ae8e680:data/security-policy.json`:
   `fail_on=["critical","high"]`, `pr_fail_on=[]`, `enforce_events=["schedule","workflow_dispatch"]`,
   `require_fix=true`, `issue_severities=["critical","high"]` — report-only on PRs, never a gate.
   `make check-security-scan` rc=0: `4 pinned scanner refs (sweep: syft, trivy, grype, semgrep; one
   image per tool, Syft included (issue #746); no secret needed; the workflow triggers only on
   schedule, workflow_dispatch)`. Trivy covers tree OS/Rust/Alpine + committed secrets + IaC, grype
   matches the Syft SBOM, semgrep covers SAST, gitleaks is the separate PR/push and full-history
   admission scan. `scripts/security_scan.py:624-656` (`scan_image`) deliberately runs published-image
   trivy with `--scanners vuln` only — secrets and IaC remain the tree scans' domain — and
   `findings():1049-1072` reads those reports through the vulnerability normalisers. That is a
   documented boundary, not an invisible class. `containers/scanned-images.json` names two
   allow-listed images; #3177 added `published <= scanned` as a subset check over
   `engine_image.matrix(ci=True)`, so a new published cell is covered without editing an exact roster.
   Tracked gaps, re-read today: #3268 OPEN (15 of 21 engine install lines outside the SBOM inventory),
   #3175 OPEN (published-scan artifact handoff on a live push cell), #3157 CLOSED/COMPLETED at
   `c33b1ed9e` (publish cells now write per-cell attribution metas and named artifacts). No new gap.

3. **Dependency-pin validity** — `git show 41ae8e680:containers/scanners/digests.json` pins grype
   `0.122.1-r0` @ `sha256:459a5727…`, semgrep `1.165.0-r0`, syft `1.57.2-r0`, trivy `0.70.0-r5`, one
   immutable image digest per tool. `git show 41ae8e680:scripts/security_scan.py` carries
   `SCANNER_BASELINE["grype"]="0.122.1-r0"`: the #3298 alignment is present and #3299's later pin bump
   did not re-open it (the stale `0.121.3-r2` exists only in the dirty shared tree). The committed
   semgrep pack hashes exactly to its recorded stamp:
   `git show ...:rules/default.yml | sha256sum` →
   `35377b8f3956d14a382d44886fa2b76a81ddb78c64744d8ae01af9f063ab5828`, matching `rules_sha`.
   `make check-scanner-images`, `make check-gitleaks-pin` and `make scanner-freshness` all rc=0;
   freshness printed `4 pins checked against https://packages.wolfi.dev/os/x86_64/APKINDEX.tar.gz;
   none lags the newest published build beyond the 7d grace`. Re-read today: #3291 CLOSED/COMPLETED
   at `9d5517f43` (#3298), #3292 CLOSED/COMPLETED at `938e027fa` (#3299), and the #3302 frozen-Syft-pin
   test is the anchor commit itself. No third pin defect.

4. **Scan-rule-set freshness** — `RULES_BASELINE_DAYS=30`, `rules_captured_at=2026-11-08`,
   `rules_count=1073`; at the audit date the pack is 21 days old and reaches the 30-day floor on
   2026-12-08. The gate itself is green (`make scanner-freshness` rc=0, tree pack hash matches).
   The *delivery* hole filed as #3295 remains live: `git show 41ae8e680:.github/workflows/semgrep-rules-refresh.yml:154`
   still stages only `containers/scanners/semgrep/rules/default.yml` and `containers/scanners/digests.json`,
   with no `agent-wiki/<stem>.md` note, so `make check-docs` reds `change->note` on the refresh PR and
   the 2026-11-15 capture cannot land. #3295 re-read OPEN with `security` + `agent:implement`; it is
   tracked and not re-filed.

5. **Admission-gate coverage** — six make gates at the anchor, all rc=0 from the clean worktree:
   `check-security-scan`, `scanner-freshness`, `check-scanner-images`, `check-security-issues`,
   `check-security-bumps`, `check-security-bot`. `security-scan.yml` keeps the #3256 shape: structure
   and freshness are captured with `continue-on-error` and raised in the LAST step after issues,
   bumps and uploads; the report steps stay guarded by `always() && hashFiles('security-reports/*')`.
   `scripts/security_scan.py::blocking():1076-1098` exempts exactly `SECRET_SOURCE`, `SEMGREP_SOURCE`
   and `MISCONFIG_SOURCE` from `require_fix` while still applying `fail_on`, so an unfixable advisory
   is suppressed but a committed credential, SAST hit or IaC misconfiguration is not. No new
   uncovered failure path in the daily pipeline; the refresh PR's own admission remains #3295.

## Findings

No new finding: `re-audited at 41ae8e680, no findings`. Three scan-coverage items remain tracked
(#3268, #3175; #3157 now closed at `c33b1ed9e`), the rule-refresh delivery finding #3295 stays OPEN,
and three findings closed since the previous audit (#3291 at `9d5517f43`, #3292 at `938e027fa`, the
#3302 test defect at `41ae8e680`) were each re-verified by the mechanism being absent from the tree.
Nothing was re-filed and nothing was implemented by this lane.

## Not covered

No scanner image was pulled or rebuilt locally, no advisory database was queried by hand, and no PR
was merged, rebased or force-pushed. Other lanes' worktrees and the dirty shared checkout were
observed only and never modified; no worktree was pruned and no live run was cancelled. Any future
finding would be filed as a refined six-section issue tagged `security` + `agent:implement` and routed
to the implement queue, never patched here, and never by weakening a gate.
