# Security own-domain audit at `a560253b4` (audit home #1245)

## Change

The security lane's empty-queue own-domain audit was measured at freshly fetched canonical
`origin/main=a560253b4f2e39239d7100b9424260377fb18f5e` (1602-line `AGENTS.md`, 109563 bytes), in a
clean worktree cut from that sha. This is a measurement-and-record change: no scanner image, policy,
workflow, gate, pin or product code was changed by this pass. Issue #1245 was already CLOSED when the
pass ran and stays closed; this record does not reopen or re-close it.

## What was enumerated (command, population, result)

1. **Anchor and provenance** — `git fetch origin main`, `git rev-parse origin/main` →
   `a560253b4f2e39239d7100b9424260377fb18f5e`; `git cat-file -t a560253b4f` → `commit`; anchor equals
   live `origin/main`. Only two commits since the prior audit at `3dbc890bd`: `c5c9fa5eb` (hermetic
   change-path tests, #3275/#3284) and `a560253b4` (that audit's own record, #3293).
2. **Scan coverage / vulnerability classes** — `data/security-policy.json` at the anchor:
   `fail_on=["critical","high"]`, `pr_fail_on=[]`, `enforce_events=["schedule","workflow_dispatch"]`,
   `require_fix=true`, `issue_severities=["critical","high"]` — the scan stays report-only and never
   gates a PR. `make check-security-scan` reports `4 pinned scanner refs (sweep: syft, trivy, grype,
   semgrep; one image per tool, Syft included (issue #746); no secret needed; the workflow triggers
   only on schedule, workflow_dispatch)`. Trivy covers OS/Rust/Alpine + committed secrets + IaC,
   grype covers SBOM packages, semgrep covers SAST, syft supplies the SBOM; gitleaks is wired as the
   separate PR/push and full-history admission scan. `security-scan.yml:156` scans two published
   images by digest in the scheduled sweep; per-engine publish-time scans are a separate path. Three
   coverage gaps are already tracked and were not re-filed: #3268 (15 of 21 engine install lines
   outside the SBOM inventory), #3157 (28 of 29 published engine images scanned into an expiring log)
   and #3175 (the published-scan artifact handoff on a live push cell).
3. **Dependency-pin validity** — `containers/scanners/digests.json` at the anchor pins grype
   `0.122.1-r0`, semgrep `1.165.0-r0`, syft `1.57.2-r0`, trivy `0.70.0-r5`, one immutable image digest
   per tool and the semgrep pack `rules_sha=35377b8f…`, `rules_count=1073`, `rules_captured_at=2026-11-08`.
   `make check-scanner-images` rc=0; `make scanner-freshness` rc=0 (`4 pins checked` against the live
   Wolfi x86_64 index, none past the grace window). The two pin-validity findings filed at the prior
   anchor, #3291 (grype baseline one release behind the pin) and #3292 (grype bakes ungated Syft
   `1.57.1-r2`), were re-read OPEN with `security` + `agent:implement` and are not duplicates of this
   pass; no third pin defect was found.
4. **Scan-rule-set freshness** — `make scanner-freshness` rc=0 and the committed semgrep pack validates,
   but the refresh *delivery* path has a measured hole. Run `43721534263` (2026-11-15) resolved
   upstream `p/default` through the pinned semgrep image and produced
   `rules_sha=38d0935ccd57d19884d307859433939cefc9492ac71d0ddeed863e289bf04312`,
   `rules_captured_at=2026-11-15`. PR #2711 (head `568ceb93`) is CLOSED with `mergedAt=null`; its scope
   run `43721616086` failed `make check-docs` with `change->note: this branch changes
   containers/scanners/digests.json (+1 more) but adds no agent-wiki/<stem>.md note`, because
   `.github/workflows/semgrep-rules-refresh.yml:154` stages only the pack and the digests. At the
   anchor the pack is still the 11-08 capture (21 days old, 9 days from the 30-day floor on
   2026-12-08). Filed as the refined six-section finding #3295, labelled `security` +
   `agent:implement`, with a claim/acceptance comment; not implemented here.
5. **Admission-gate coverage** — six make gates at the anchor, all rc=0: `check-security-scan`,
   `scanner-freshness`, `check-scanner-images`, `check-security-issues`, `check-security-bumps`,
   `check-security-bot`. `security-scan.yml:125-142` captures `structure` and `freshness` with
   `continue-on-error` and raises them in the LAST step (`:243`), after issues, bumps and uploads —
   the #3256 shape stays fixed. The uncovered path is the refresh PR's OWN admission: `check-docs`
   reds deterministically on its two-file commit, so auto-merge defers and the re-pin never lands;
   that is the exposure in #3295.

## Findings

One new finding: #3295 (semgrep refresh PR cannot satisfy `check-docs`; the 2026-11-15 pack landed
nowhere). Three scan-coverage gaps remain tracked in #3268 / #3157 / #3175 and two pin-validity
findings in #3291 / #3292 — none re-filed. Cleared: scan-rule-set *gate* freshness (`scanner-freshness`
rc=0, #3256 mechanism absent from the daily path) and admission-gate coverage of the daily scan itself
(six gates rc=0, reporting steps still guarded by `always() && hashFiles()`).

## Not covered

No scanner image was pulled or rebuilt locally, no advisory database was queried by hand, and no PR
was merged, rebased or force-pushed. Other lanes' worktrees, including the ones already at this sha,
were observed only and never touched; no worktree was pruned and no live run was cancelled. The
finding's fix belongs to the implement lane; this record does not close #3295.
