# merge-time-conflict-marker-check

## Why

Issue #5042 (filed from #5040): the tree-side gate `scripts/check_conflict_markers.py` catches a git
conflict marker only after it has landed. Measured on `origin/main` at head `eb88b5ec7`, `mk/bots.mk`
line 420 was the literal line `>>>>>>> 1c88475ea (feat(bots): wire the verdict claim cycle to make
targets)` - the residue of a squash merge of PR #5035 - and no merge-time check refused it. The tree
gate runs on the next unit battery, so between the squash and that run `main` carries a half-resolved
conflict, and a Makefile marker is a broken target the moment make parses it.

The only place that can refuse the shape before it is committed is the PR's own lane, which has the
diff in hand.

## What changes

- `scripts/check_conflict_markers.py` gains a `diff-check` action that reads the PR's unified diff
  (`git diff <base> <head>`, supplied by the workflow as `PR_BASE`/`PR_HEAD`), tracks the new-file line
  number per hunk, and fails on an **added** line that is exactly a conflict marker at column 0. The
  marker rule is the single existing `MARKER`/`CHEVRON` definition - the diff check reuses it, it does
  not redefine the shape. A file whose added markers contain no chevron (a bare `=======` used as a
  setext heading) is not a finding, and the dated allowlist in
  `tests/fixtures/conflict-marker-exceptions.json` exempts a fixture that legitimately carries one.
  Output names the offending file and line.
- `mk/gates.mk` gains `check-pr-conflict-markers` (`.PHONY`, `##` help), and `.github/workflows/ci.yml`
  runs it in the scope lane for PR runs only; a push to main prints a no-op line because the tree gate
  already covers `main`.
- `tests/test_check_conflict_markers.py` proves a diff that adds a marker is refused, a clean diff
  passes, the finding names file and line, a setext `=======` added alone is not a finding, and the
  step is wired into the merge lane.

The unit-tree gate stays in `ci-unit` as the backstop, so the rule holds even when the merge check is
bypassed.

## Out of scope

- Teaching GitHub's own merge gate to reject a conflicting *branch pair* (that is GitHub's
  `mergeStateStatus`, not a repo gate) - nothing in this change touches branch conflict detection.
- Extending the check to added markers at column > 0 (an indented marker is content, exactly as the
  tree gate already decides).
