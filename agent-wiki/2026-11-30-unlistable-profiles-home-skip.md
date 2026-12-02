# 2026-11-30 — unlistable profiles home skips loudly under root

Issue #3447 reported the named unit test red on `origin/main` at `b8780ff17`. Reproduced in
`llgenie/test:latest` as root: `guard.main(["check", ...])` accepted a mode-111
`$HERMES_PROFILES_HOME` because `iterdir()` succeeds for root, so the first assertion (`SKIPPED`
in stderr) failed and a `SNAPSHOT` caveat appeared instead.

## Verified against the spec

- `holds_a_profile` now rejects any directory with no read bit before probing its contents, so
  root's mode-bit bypass cannot call an unlistable base answerable.
- `SKIPPED` names `$HERMES_PROFILES_HOME` and the rejected directory; the green line carries
  `tree checks only, LIVE RULEBOOKS NOT COMPARED`; exit is 0.
- The readable-live positive control still exits 1 with `FAIL live-longer`.
- Both regressions carry `# Given / # When / # Then` markers in `tests/test_agent_profiles.py`.
- The change is spec-tracked in `openspec/changes/unlistable-profiles-home-skip/`.

Decisions: classify listability from the directory's own mode bits, not from the uid's effective
access — a mode-111 directory is unlistable for ordinary users by definition, and tying the gate
to the test image's uid would make the contract change with the runner.

References: issue #3447 (this change) and issue #923 (the loud-skip contract). The single vehicle
is branch `agent/issue-3447-unlistable-base`; its PR number is recorded in the finish comment on
the issue.
