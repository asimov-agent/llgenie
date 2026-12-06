# Tasks: fix-top-tier-fit-floor

- [x] Reproduce the failure deterministically at the head, in the CI image
- [x] Add `TIER_FLOOR_POOL_FRAC` and `fit_floor_bytes()` to `scripts/llgenie_serve.py`
- [x] Derive the top-tier quality filter from that floor inside `discover_top_tier`
- [x] Print the arithmetic when nothing fits
- [x] Hermetic tests: floor is pool-relative, band is never empty, small pool offers the largest fitting quant, nothing-fits prints the numbers
- [x] Harden `test_family_dry_run_known_lowend_one_provider`: every listed row must fit the pinned card, full stdout on failure
- [x] Record the change: dated `agent-wiki/` note, `docs/changes.d/` row, `CHANGES.md` index
- [x] Pre-push proofs: `make lint`, `pytest` on the touched test files, `make openspec-validate NAME=fix-top-tier-fit-floor`, `make check-docs`
