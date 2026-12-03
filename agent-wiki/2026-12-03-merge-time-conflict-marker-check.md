# Merge-time conflict-marker check (issue #5042)

## What was verified

- `scripts/check_conflict_markers.py` now carries two halves of one rule. The tree scan (issue #5040)
  reads `git ls-files`; the new `diff-check` reads a unified patch, walks hunks, tracks the new-file line
  number of every added line and refuses an added column-0 marker. Both use the same `MARKER`/`CHEVRON`
  definitions - the shape is defined once.
- The hunk-header arithmetic is the part that matters for a reviewer: `@@ -418,7 +418,9 @@` seeds the
  counter at 417, context and added lines advance it, removed lines do not, so the reported number is the
  line the marker would occupy in the landed file (`mk/bots.mk line 419` in the fixture patch), not a
  diff offset.
- Wiring: `check-pr-conflict-markers` is a `.PHONY` `##` target in `mk/gates.mk`, and
  `.github/workflows/scope.yml` runs it in the scope lane for `pull_request` events, publishes it as an
  eleventh named gate verdict (`gate_pr_conflict_markers`), and prints a no-op line on a push to main.
  `make check-conflict-markers` stays a `ci-unit` step, so the backstop still holds.
- `pytest tests/test_check_conflict_markers.py -q` at this head: 14 passed, 0 failed - a planted marker
  is refused, a clean patch passes, a setext `=======` added alone is not a finding, an indented marker is
  content, an allowlisted fixture may add its marker, and the wiring is asserted.

## Key decisions

- **The PR lane, not GitHub.** GitHub's own merge gate reports `mergeStateStatus` for a branch conflict;
  it cannot see a marker a squash leaves behind. The repo's scope lane is the only place holding the diff
  before the merge, so the check lives there (issue #5042, step 1).
- **Same rule, same exceptions.** The diff half reuses the tree half's marker regex and the dated
  allowlist in `tests/fixtures/conflict-marker-exceptions.json`, so a fixture that legitimately carries a
  marker is exempt in both directions. Column-0 only, chevron required - identical to the tree gate.
- **The unit gate is kept.** The check stays in `ci-unit` (issue #5040) because a marker can still reach
  `main` through a route the PR lane never sees; two gates, one definition.

## Status

OpenSpec change `merge-time-conflict-marker-check` validated; the lane is
`fix/merge-time-conflict-marker`. Deferred to its own issue: nothing - GitHub-native branch-conflict
refusal is out of scope and stays GitHub's job.
