# The census sentence is rendered from the same measure the gate reads (#6554)

`docs/ARCHITECTURE.md` states a census of the tree — the tracked count, one number per content dir,
the change count, the wiki-entry count, the `tests/test_*.py` count — beside a `measured at <sha>`
pointer. `make check-architecture-census` re-derives each of those from the tree at that sha, but
nothing wrote them back: a lane that re-stamped the pointer left the arithmetic behind it, and lanes
hand-patched the sentence with their own one-liners. Measured 2026-12-08 against `origin/main`
`2bd3162c3`, 24 census claims across the open lanes disagreed with the tree they cited.

`scripts/check_architecture_census.py` now has a third verb. `make census-render` reads the pointer the
document already names, runs the gate's own `measure()` on it, and rewrites every token in
`CLAIM_SPELLINGS` — including the derived "named content dirs sum to N" and "the remaining N tracked
files". If the pointer names a ref the checkout does not contain, the render exits 1 and writes
nothing, so a lane cannot render against a commit it does not have. The renderer never reddens a
lane: the gate next to it does the deciding, and the render's output says how many claims it touched.

Verified against the spec on this tree: `make -s census-render` then `make -s check-architecture-census`
both rc=0; `pytest -q tests/test_architecture_census.py` rc=0 with 19 tests, four of them new (a stale
claim repaired and the gate then green, a second render byte-identical, an unknown pointer refusing to
write, the sum and remainder recomputed from the cells beside them); `make -s openspec-validate
NAME=census-prose-renderer` rc=0; `make -s lane-preflight` rc=0.
