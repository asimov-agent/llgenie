# Security own-domain four-surface audit at `ec1bfbbea` (audit home #1245)

## Change

The security lane's empty-queue own-domain pass was measured at freshly fetched canonical
`origin/main=ec1bfbbea5c1b42399a308fb580ca97f0feba1fe` (`docs(reviewer): record machine-readable
verdict retraction contract (#3318)`), in a clean detached worktree cut from that sha and rebased to
the same tip with a fresh `git fetch origin main`. `AGENTS.md` there is 1602 lines / 109563 bytes,
sha256 `24a4d602809cd829fac8c214f963ed95b79754e09cf3f53a200ae8d6c0a48280`. This record changes
only documentation: no scanner image, policy, workflow, gate, pin or product code changed. Audit
home #1245 was already CLOSED when the pass ran and stays closed.

Four commits landed since the preceding audit at `a708c909`: #3295 docs, #3306 (re-pin docs and
refresh attempts), #3318 and this tip's docs change. The re-pin landed a new semgrep pack, so
rule-set freshness was re-measured against upstream, not restated from the earlier note.

## What was enumerated (command, population, result)

1. **Anchor and provenance** — `git fetch origin main` → `ec1bfbbea5c1b42399a308fb580ca97f0feba1fe`
   (twice, before the worktree and before the record branch); `git worktree add --detach … ec1bfbbea`
   and a second worktree at that same sha. All measurements below came from those clean trees or
   from the canonical API, never from a checkout carrying another lane's edits. A start comment with
   the sha and a claim on #1245 was posted and read back before the first measurement.

2. **Scan coverage (vulnerability classes)** — `data/security-policy.json`: `fail_on=[critical,high]`,
   `pr_fail_on=[]`, `enforce_events=[schedule,workflow_dispatch]`, `require_fix=true`; a PR never
   gates (issue #738). Last scan artifact, run `46265048503` @`a708c909`, downloaded outside the
   checkout: `scripts.security_scan.findings()` normalises 521 findings across trivy (467), semgrep
   (52) and grype (2); `image-agent.trivy.json` and `sbom.cdx.json` are present. The 128 `errors`
   rows in `semgrep.json` were negative-controlled with the pinned semgrep image
   `sha256:180c3f7e…` over three fixtures: the curl-eval rule fired on the plain control, on a real
   workflow copy with unrelated parse errors, and on a `${{ github.sha }}`-bearing snippet that
   itself raised `PartialParsing`. The errors are visible in the report but did not suppress those
   detections, so no new coverage finding was filed; the no-fix HIGH coverage gap already filed as
   #3319 stays with its owner.

3. **Dependency-pin validity (the #1252/#1262 unsat-pin class)** — `python3 scripts/engine_pins.py
   check` → `[engine-pins] OK: 6 engine pin(s) inventoried and (where scanned) in the SBOM`, rc=0.
   `uv pip compile tools/requirements.in --python-version 3.11` and `uv pip compile
   tools/requirements-dev.in tools/requirements.txt --python-version 3.11` both resolved rc=0 with
   the `-c tools/security-floors.in` constraint honoured; newest-available versions differ from the
   committed pins (freshness, another lane's work) but no pin is silently unsatisfiable.
   `make check-security-bumps` rc=0. No finding.

4. **Scan-rule-set freshness** — `containers/scanners/digests.json`: `rules_captured_at=2026-11-29`,
   `rules_count=1073`, `rules_sha=801eaa526c37df1586d8336267542823956fac7805e5ed287e33637c4f72ef9c`.
   `sha256sum containers/scanners/semgrep/rules/default.yml` is identical; `scripts.semgrep_rules.fetch()`
   + `neutralise()` over `https://semgrep.dev/c/p/default` produced the same sha and 1073 rules, so
   the committed pack is byte-parity with the live upstream pack and 0 days old against the 30-day
   floor (`scripts.security_scan.refresh_attempt_problems() == []`). Clean.

5. **Admission-gate coverage (one new finding)** — `make check-security-scan check-security-issues
   check-security-bot check-security-bumps` and `python3 scripts/engine_pins.py check` all rc=0, but
   the #3295 attempt-record mechanism cannot name a capture whose re-pin PR never landed: the sole
   writer (`scripts/semgrep_rules.py::docs()`) and every commit/push step in
   `.github/workflows/semgrep-rules-refresh.yml:119-199` are gated on `changed`. Scheduled run
   `43721534263` resolved `38d0935c…`; PR #2711 was CLOSED unmerged at `2026-11-15T23:31:09Z`; the
   row on `main` carries `"run_id": "manual"` because #3306 backfilled it by hand. Filed as refined
   issue #3321 with `security` + `agent:implement` read back and a claim+acceptance comment; the
   implement lane owns the patch.

## Result

One finding filed (#3321); three surfaces clean at the named sha. No gate was weakened, no PR was
merged by this record, no scanner image or policy was touched, and no worktree was pruned. The
audit is one pass and does not loop.

## Technical

Evidence for every count above is in issue #3321's `## Technical` and in the #1245 thread; the
record PR body names the commands and run ids. Ownership of the fix is the implement lane; this
lane reported scope only.
