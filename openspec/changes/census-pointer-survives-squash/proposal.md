---
name: census-pointer-survives-squash
about: The census pointer must be reachable from origin/main, not just from HEAD
status: active
---

# Make the census pointer survive the squash (issue #5934)

## Proposal

`scripts/check_architecture_census.py` requires the doc's `measured at <sha>` pointer to be a real
commit that is an ancestor of `HEAD`. A branch head is an ancestor of `HEAD` while the branch is
open, and stops being reachable from `main` the moment a squash merge replays its commits into one
new commit and the branch is deleted. So the gate passes in the lane and reddens `main` afterwards:
`docs/ARCHITECTURE.md` on `main` at `a55a452df` names `e226ea622ad638207f7d6c0e8a5b1982971ab807`,
the head of the branch behind #5916 (squashed as `2b3ec9df0`), and CI run 47495323472 fails step
25/59, `make check-docs` (rc=2), with "the census has no usable referent".

`scripts/architecture_bot.py::census_referent` already resolves the pointer to
`merge-base(origin/main, HEAD)` for exactly this reason (issue #1236) — the gate simply never checks
the rule it writes with.

## Motivation

Measured on `main` at `a55a452dfb64b2099fcc772c4a64555ebd4112af`, CI run 47495323472: `[ci_unit]
FAILED step 25/59: make check-docs (rc=2)`. The same class was filed as #1051, #1246, #2134 and
#1236; each was fixed by hand-repinning the doc, which fixes one occurrence and leaves the rule
unenforced.

## Change

- `scripts/check_architecture_census.py`: a new `pointer_is_orphaned(sha)` reports whether the
  pointer is reachable from `refs/remotes/origin/main` (or `origin/HEAD`); `check()` adds the
  finding when a pointer is an ancestor of `HEAD` but not of `origin/main`, naming the sha and the
  squash. When the checkout has no `origin/main` remote-tracking ref the rule is not evaluable and
  is skipped.
- `docs/ARCHITECTURE.md`: the census is re-pinned to `a55a452dfb64b2099fcc772c4a64555ebd4112af`
  with the counts measured there.
- `mk/gates.mk`: the `check-architecture-census` help line states both requirements.
- `tests/test_architecture_census.py`: fixtures that replay a squash in a real scratch git repo.
- `agent-wiki/` note + `docs/changes.d/` fragment.

## Acceptance

- [ ] A pointer that is an ancestor of `HEAD` but not of `origin/main` reds, naming the pointer and
  the squash.
- [ ] A scratch repo replaying a squash (doc pinned to the orphaned branch head) fails with that
  finding, and passes once the pointer names a commit `origin/main` contains.
- [ ] The rule is skipped when no `origin/main` ref exists, so every existing fixture still passes.
- [ ] `make check-docs` is green against the re-pinned census on this branch.
- [ ] `make lint`, `make check-wiring`, `make openspec-validate NAME=census-pointer-survives-squash`
  and the unit battery exit 0.
