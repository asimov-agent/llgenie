# Tasks

- [x] Add `render()` to `scripts/check_architecture_census.py`: resolve the document's pointer,
  measure the tree at it, rewrite every census token including the dir sum and the remainder.
- [x] Exit 1 and write nothing when the pointer names a ref the checkout does not contain.
- [x] Wire `make census-render` in `mk/gates.mk` (with `.PHONY`) before `make check-architecture-census`.
- [x] Name `make census-render` in `docs/BOTS.md` prose and regenerate the target table.
- [x] Cover the renderer in `tests/test_architecture_census.py`: stale claim repaired, idempotence,
  bad pointer, derived sum and remainder.
- [x] Write the dated record in `agent-wiki/` and its `docs/changes.d/` index row.
- [x] Verify before pushing: `make -s census-render`, `make -s check-architecture-census`,
  `pytest -q tests/test_architecture_census.py`, `make -s openspec-validate NAME=census-prose-renderer`
  and `make -s lane-preflight` all exit 0.
