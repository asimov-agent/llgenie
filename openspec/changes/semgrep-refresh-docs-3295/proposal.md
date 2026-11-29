# Make the semgrep refresh re-pin satisfy the docs gate and name a discarded attempt (issue #3295)

## Why

Measured at canonical `origin/main` `938e027faf5daf9c500b6fcff5a2912f7718996a` (fetched 2026-11-29) and at the issue's base `a560253b4f`: the 2026-11-15 run `43721534263` captured a new 1073-rule pack (`rules_sha=38d0935ccd57d19884d307859433939cefc9492ac71d0ddeed863e289bf04312`, `rules_captured_at=2026-11-15`) but re-pin PR #2711 (`568ceb93`, CLOSED, `mergedAt: null`) was never merged. Scope run `43721616086`, job `132834680755`, step `make check-docs` printed `[check-docs] ERROR: change->note: this branch changes containers/scanners/digests.json (+1 more) but adds no agent-wiki/<stem>.md note — a behavioural change owes a note (and its docs/changes.d/<stem>.md row); see issue #1123`. `.github/workflows/semgrep-rules-refresh.yml:154` stages exactly the two pack paths, so every refresh produces a behavioural change the docs gate must reject. Main still carried the 2026-11-08 pack at the time of filing (21 days old at base, floor `RULES_BASELINE_DAYS = 30`).

## What Changes

1. `scripts/semgrep_rules.py`: a `docs` command that, after a successful capture, writes `agent-wiki/<captured>-semgrep-rules-refresh.md`, its `docs/changes.d/<stem>.md` row, and a machine-readable `containers/scanners/semgrep/refresh-attempts.json` record (`attempted_at`, `rules_sha`, `run_id`) of the capture. The stem is derived from `rules_captured_at`, so a same-day re-capture updates the same files rather than spawning duplicates.
2. `mk/security.mk` + `Makefile`: a `semgrep-rules-refresh-docs` make target that runs the new command and renders `CHANGES.md` from the fragments. The workflow calls only make targets, never a bare `python3 scripts/...`.
3. `.github/workflows/semgrep-rules-refresh.yml`: when (and only when) the pack actually changed, run `make semgrep-rules-refresh-docs` and stage the note, the fragment, the rendered `CHANGES.md`, the attempt record and the two pack files before the existing secret scan and re-pin commit. No docs are generated for a no-op refresh.
4. `scripts/security_scan.py`: a pure, unit-testable gate that names a recorded refresh attempt whose `attempted_at` is newer than the committed `rules_captured_at` while it is younger than `RULES_BASELINE_DAYS` — i.e. a re-pin that never landed, before the recency floor is reached. Absence of a record is not a finding; the gate is an addition to `make check-security-scan`, not a replacement.
5. Regression tests with a negative control: doctored attempt record reds the gate, restored record greens it; the generated note/fragment/attempt record are checked for parity with the captured sha and for a no-op re-run.
6. A re-capture through the pinned image (`ghcr.io/asimov-agent/llgenie/semgrep:5954e2aad609`) with `rules_sha == sha256(default.yml)`, a fresh `rules_captured_at` and the current `rules_count`, landed in this PR so main does not keep the 11-08 pack.

## Impact

- Changed: the refresh workflow, `mk/security.mk`, `Makefile`, `scripts/semgrep_rules.py`, `scripts/security_scan.py`, `docs/SCANNERS.md`, one new test module, one `agent-wiki/` note, one `docs/changes.d/` fragment (and rendered `CHANGES.md`), the two pack files and the new attempt record.
- Unchanged: `RULES_BASELINE_DAYS` (30), `data/security-policy.json` (`fail_on`, `pr_fail_on`, `enforce_events`, `require_fix`, `issue_severities`), every allowlist, pinned scanner image digests, inline `# nosemgrep` carves. No docs-gate carve, no `docs-exceptions.json` entry, no `continue-on-error` on `check-docs`, no merge and no push to `main`.

Refs: issue #3295 (six-section finding, measured at `a560253b4f` and re-verified at `9d5517f4`); original refresh path #2283; docs gate #1123. No adjacent `closes #3295` token is added to the re-pin PR body — this PR closes #3295, the generated re-pin does not.
