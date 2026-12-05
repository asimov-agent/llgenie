# The census pointer must be a commit main can still reach (issue #5934)

## What was verified against the spec (`openspec/changes/census-pointer-survives-squash/`)

- **The rule the writer already used is now checked.** `scripts/check_architecture_census.py`
  gains `main_remote_refs()` and `pointer_is_orphaned(sha)`: when the checkout holds
  `refs/remotes/origin/main` (or `origin/HEAD`), the doc's `measured at <sha>` must be reachable
  from it. `scripts/architecture_bot.py::census_referent` has pinned the pointer to
  `merge-base(origin/main, HEAD)` since issue #1236; nothing enforced it, so a lane could pin the
  census to its own head.
- **A branch head passes in the lane and dies on main.** A squash merge replays the branch's
  commits into one new commit and deletes the branch, so the head stops being an ancestor of main.
  `main` at `a55a452df` carried exactly that: CI run 47495323472 failed step 25/59,
  `make check-docs` (rc=2), on the pointer `e226ea622ad638207f7d6c0e8a5b1982971ab807`, the head of
  the branch behind #5916 (squashed as `2b3ec9df0`).
- **No denominator, no rule.** With no `origin/main` ref the reachability check returns `None` and
  the census is judged on its counts alone, so scratch fixtures and fresh clones never false-red.
- **Tests pin the shape.** `tests/test_architecture_census.py` gains three fixtures over a real
  scratch git repo: origin/main at the base with the doc pinned to the branch head reds naming the
  sha and the squash; the same pin passes once origin/main contains it; a repo with no remote ref
  skips the rule. 15 tests pass in the file.

## Live census

`docs/ARCHITECTURE.md` is re-pinned to `a55a452dfb64b2099fcc772c4a64555ebd4112af`, measured there:
tracked 7790, `data/` 28, `skills/` 19, `containers/` 67, `tests/` 397, `scripts/` 227,
`openspec/` 3114, `agent-wiki/` 1207, `docs/` 1218, `agents/` 1421 (nine named dirs 7698, 92
elsewhere), 797 changes, 1207 entries, 343 `tests/test_*.py`.

## Decisions

- The gate keeps requiring the ancestor-of-`HEAD` half: a pointer from a foreign lineage is still a
  doc defect even if main can reach it.
- The fix is a check, not a re-pin ritual: #1051, #1246, #2134 and #1236 each re-pinned the doc once
  and left the rule unenforced.
