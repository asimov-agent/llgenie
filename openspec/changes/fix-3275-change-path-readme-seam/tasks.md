# Tasks — fix-3275-change-path-readme-seam

- [x] 1. OpenSpec change `fix-3275-change-path-readme-seam`: proposal + spec (G/W/T per scenario with `- **Test:**` lines) + this checklist, written before any code edit
- [x] 2. `scripts/model_engine_pick.py::matrix()` accepts `readme_path` / `readme_text` and threads them into `trend_list()`; default `None` stays byte-identical
- [x] 3. `tests/fixtures/tier-order-README.md` committed: stable tier-local table + a different global "Most loved" order
- [x] 4. `tests/test_pick_matrix.py` reads the fixture through the seam; the four matrix nodes keep exact URL/row assertions with no skip/deselect; negative control proves tier-vs-global discrimination
- [x] 5. `tests/test_registry_sync_trend.py::test_ordering_oracle_discriminates_tier_local_from_global_readme_order` reads the fixture README, keeps its tier-exists / equality / discrimination assertions
- [x] 6. `.github/workflows/registry-sync.yml` checkout gets `fetch-depth: 0`; `tests/test_ci_publish_order.py` negative-control test fails on the pre-fix shallow checkout and passes after
- [x] 7. Reproduce: `make sync-registry` on the clean head then the four named nodes pass (no skip/deselect); revert the synced data before committing
- [x] 8. Docs: dated `agent-wiki/2026-11-29-change-path-readme-seam-3275.md` + index row referencing #3275, with `make check-docs` green
- [x] 9. Gates: `make openspec-validate NAME=fix-3275-change-path-readme-seam`, `make check-workflows`, `make lint` and `make check-docs` exit 0; the four named tests plus both negative controls pass in a standalone clone at the exact head (`verify-6tests-standalone.log`), and the full `make test-unit` leg is judged at the PR head by CI — the only local full-suite failure, `tests/test_agent_profiles.py::test_an_unlistable_base_skips_and_names_the_directory_it_rejected` (live-profile SNAPSHOT race), reproduces unchanged on clean `origin/main` 945fcb4f3 and is outside this diff.
