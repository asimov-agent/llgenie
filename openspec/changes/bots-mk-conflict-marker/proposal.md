# bots-mk-conflict-marker — proposal

Issue: [#5040](https://github.com/asimov-agent/llgenie/issues/5040)

## Why

`main` at head `eb88b5ec7c9f82f1a9e76de081972925f5717b42` ships a git conflict marker as ordinary
text. `mk/bots.mk` line 420 is, literally, the single-line string

    >>>>>>> 1c88475ea (feat(bots): wire the verdict claim cycle to make targets)

wedged between the `verify-closure:` target header (line 419) and its recipe (lines 421-422). There
is no matching `<<<<<<<` or `=======` anywhere in the file: the line is the residue of a half-resolved
conflict that a squash merge carried into the landed tree (`git log --oneline -3 -- mk/bots.mk`
attributes it to `eb88b5ec7`, PR #5035).

Measured consequences:

1. the file is misleading at the point of review - the `verify-closure` target's provenance is
   interrupted by a marker naming a commit that is not in the branch's history;
2. no gate looks for markers, so the shape can recur: `lint` checks trailing newlines and markdown
   blank lines, `check-empty-files` catches zero-byte additions, `check-file-hygiene` catches runtime
   artifacts - none of them reads for a conflict marker. A squash that leaves a marker in a
   Makefile, a workflow or a spec reaches `main` unchallenged;
3. `verify-closure` is the gate that proves a merged PR closed its issue (issue #5024). A corrupted
   definition sitting in front of it is exactly the kind of drift a landing gate should not be able
   to carry.

## What Changes

- **`mk/bots.mk`** - delete the stray `>>>>>>>` line so the `verify-closure` header and recipe sit
  together as written.
- **`scripts/check_conflict_markers.py`** (new, stdlib only) - the gate: scan every file git tracks
  and flag a line that is exactly a conflict marker (`<<<<<<<`, `=======`, `>>>>>>>`, optionally with
  a trailing label) anchored at column 0. A file is a finding only when it carries a chevron
  (`<<<<<<<` or `>>>>>>>`); a lone `=======` is a markdown setext heading, not a conflict. Findings
  are listed as `path: conflict marker on line(s) N` - paths and line numbers, never content.
- **`tests/fixtures/conflict-marker-exceptions.json`** - the dated allowlist (reason + date + issue),
  mirroring the file-hygiene fixture. An entry whose file is no longer tracked, or no longer holds a
  marker, is STALE and fails: an exemption cannot outlive its reason.
- **`mk/gates.mk`** - `check-conflict-markers` and `conflict-markers-report` targets (`##` help lines,
  declared `.PHONY:`), wired to the new script.
- **`scripts/ci_unit.py`** - `make check-conflict-markers` runs in the `ci-unit` sequence, directly
  after `make check-file-hygiene`.
- **`scripts/issue_bot_gates.py`** - `check-conflict-markers` is classified in `DEFERRED` with its
  rationale (it reads tracked content, not the issue-bot's own surface; `FAST_GATES` is #475's fixed
  list).
- **`README.md`** and **`docs/ARCHITECTURE.md`** - document the two targets next to the other gates.
- **`agent-wiki/2026-12-03-bots-mk-conflict-marker.md`** + its `docs/changes.d/` index row - the work
  record.

## Not covered

- Teaching `git`/CI to *refuse* a merge whose diff contains a marker before it lands (the GitHub
  merge gate is not ours to change) - the gate catches it on the next `ci-unit` run instead. Filed
  separately if pursued.
