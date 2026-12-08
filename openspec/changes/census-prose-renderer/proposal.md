# Census prose renderer (issue #6554)

## Why

`docs/ARCHITECTURE.md` states its census in prose — "The tree is 7790 tracked files: `data/` 28,
`skills/` 19 …", "(3294 changes)", "(1282 entries)", "412 `tests/test_*.py`" — beside a
`measured at <sha>` pointer. `make check-architecture-census` re-derives every one of those numbers
from the tree at that pointer and reddens a lane whose sentence lagged the stamp. Nine open lanes
carry hand-written census numbers, and the fleet stamp block beside them is written by hand too:
measured 2026-12-08 against `origin/main` `2bd3162c3`, 24 stale census claims exist across the open
lanes. The gate can diagnose the drift but has no verb that repairs it, so every lane invents its own
`sed` and gets the arithmetic wrong — one lane re-stamped the pointer and left "named content dirs
sum to 7698" behind, when the cells beside it sum to 6277.

## What changes

- `scripts/check_architecture_census.py` gains a `render` verb: it reads the pointer the document
  already names, measures the tree at that sha with the same `measure()` the gate uses, and rewrites
  every census token — the tracked count, each content-dir count, the change count, the wiki-entry
  count, the `tests/test_*.py` count, the derived dir sum and the remainder.
- A pointer that is not a commit in this checkout makes `render` exit 1 and write nothing.
- `make census-render` is wired in `mk/gates.mk` immediately before `make check-architecture-census`.
  It is a renderer, not a gate: it prints how many claims it rewrote and never fails a lane.
- `docs/BOTS.md` names `make census-render` in prose so the generated target table includes it.

## Scope

Not covered: rendering the `<!-- fleet-measure: ... -->` block (issue #6548, PR #6555 owns that
renderer), and rewriting the census sentence in the other fleet documents.
