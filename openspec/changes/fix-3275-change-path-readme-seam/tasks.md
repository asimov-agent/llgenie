# Tasks — fix-3275-change-path-readme-seam

- [x] 1. OpenSpec change `fix-3275-change-path-readme-seam`: proposal + spec (G/W/T per scenario with `- **Test:**` lines) + this checklist, written before any code edit
- [x] 2. `scripts/model_engine_pick.py::matrix()` accepts `readme_path` / `readme_text` and threads them into `trend_list()`; default `None` stays byte-identical
- [x] 3. `tests/fixtures/tier-order-README.md` committed: stable tier-local table + a different global "Most loved" order
- [x] 4. `tests/test_pick_matrix.py` reads the fixture through the seam; the four matrix nodes keep exact URL/row assertions with no skip/deselect; negative control proves tier-vs-global discrimination
- [x] 5. `tests/test_registry_sync_trend.py::test_ordering_oracle_discriminates_tier_local_from_global_readme_order` reads the fixture README, keeps its tier-exists / equality / discrimination assertions
- [x] 6. `.github/workflows/registry-sync.yml` checkout gets `fetch-depth: 0`; `tests/test_ci_publish_order.py` negative-control test fails on the pre-fix shallow checkout and passes after
- [x] 7. Reproduce: `make sync-registry` on the clean head then the four named nodes pass (no skip/deselect); revert the synced data before committing
- [x] 8. Docs: dated `agent-wiki/2026-11-29-change-path-readme-seam-3275.md` + index row referencing #3275, with `make check-docs` green
- [ ] 9. Gates: `make openspec-validate NAME=fix-3275-change-path-readme-seam`, `make check-workflows`, `make lint`, `make check-docs`, `make test-unit`, `make lane-preflight` all exit 0; all tasks ticked
