# Proposal: nofix-ownership-admission-cause

## Why

Issue #3319. Measured on canonical main at `a708c909` (re-measured on this branch's base
`fc04919b1`): `image-agent.trivy.json` from the daily scan contained 175 HIGH advisories, 87 with
**no** fixed version. `data/security-policy.json` has `require_fix=true`, and
`scripts/security_issues.py::issue_findings` dropped every no-fix advisory before filing, so 87
detected exposures had no tracker presence and no owning file. The same run's
`make security-scan-images` step failed on the syft pin's missing registry index (#2967); because
that step was a normal step, the downstream `security-scan-coverage`, `security-verdict`,
`security-issues` and the LAST raise were SKIPPED — the run was red with no verdict for its sha,
and a reader could not tell a failed scan step from a gated finding. Finally, 75 OPEN
`severity:high` findings had zero comments, no PR and no milestone, and
`security_bot.select()` kept choosing the oldest (`#3189`, a container finding) even though
`apply_plan()` refuses it — an untracked, unrepairable queue head.

## What Changes

- **Tracking, not silence:** `issue_findings()` includes no-fix advisories under the new
  `no-fix-available` label, never `auto-fixable`; `set_labels()` reconciles stale fix promises.
  `require_fix` remains the rule for bump floors in `security_bumps.py` — no gate is weakened.
- **Backfill:** a `rollup-nofix` command renders one SHA-named rollup issue listing every no-fix
  advisory with its image and the owner file from `containers/scanned-images.json`.
- **Deferred red:** `make security-scan-images` carries `id: images` + `continue-on-error: true`;
  the LAST step also raises on `steps.images.outcome == 'failure'` and prints
  `scan-step-failed` (run/job id) vs `finding-red`, so coverage/issues/verdict still run.
- **Actionable queue:** `security_bot.select()` skips `component:container` findings and names the
  skipped issue; an `ownership` observation lists and claims orphaned HIGH findings with a
  concrete republish vehicle, idempotently by marker.

## Impact

- Affected specs: `security-issue-tracking` (ADDED: no-fix tracking + rollup backfill),
  `security-scan-admission-gate` (ADDED: deferred image-step failure with named cause),
  `security-remediation-bot` (ADDED: skip uneditable container findings).
- Affected code: `scripts/security_issues.py`, `scripts/security_bot.py`,
  `scripts/security_scan.py`, `.github/workflows/security-scan.yml`, tests, one make fragment,
  one docs page, agent-wiki note, `CHANGES.md`.
- Out of scope: #2967's syft registry root cause, scanner re-runs as a substitute for a fix,
  any `fail_on`/`pr_fail_on`/`enforce_events` widening, new allowlist entries, or a push to main.
