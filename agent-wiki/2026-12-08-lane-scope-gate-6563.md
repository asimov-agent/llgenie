# A lane cannot commit the scratch its own sweep wrote (issue #6563)

## Verified against the spec

`openspec/changes/lane-scope-gate` — capability `lane-scope`. Six scenarios: a clean lane passes,
committed review records are a finding, a committed runtime cache is a finding, a root-level script is
a finding, the report half never fails, and `.gitignore` keeps the scratch out of the tree.

## The root cause, not the symptom

The sweeps run in their own worktrees and write working state next to the lane: `.review-records/*.md`,
`cache/acceptwave/*`, and ad-hoc helpers at the repository root. Nothing ignored them, so a sweep that
committed "everything in the worktree" committed the scratch with the change. Four open heads (#6555,
#6557, #6560, #6562) each carried 71 such files while `origin/main` carries none. `make lint` then
fails on the JSON caches for having no trailing newline, and the lane is red for a reason that has
nothing to do with its diff.

## The decision

The gate reads the branch's own added paths (`git diff --diff-filter=A <base>...HEAD`) rather than the
whole tree, so it judges what the lane brought in, not what the repository already carried — the same
shape as `scripts/check_empty_files.py` (issue #1509). `make lane-scope-report` prints,
`make check-lane-scope` gates; both join `ci-unit` and are classified `DEFERRED`, because `FAST_GATES`
is the fixed #475 list.

## Status

Landed as `scripts/check_lane_scope.py` with `mk/gates.mk` targets and `tests/test_check_lane_scope.py`
(7 cases). See [[2026-11-13-zero-job-zombie-retirement-2600]] for the sibling lesson: a sweep's output
belongs in one issue, not in the tree.
