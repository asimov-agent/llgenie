# trend-matrix-repin — tasks

- [x] Read the drift: `make -s check-trend-list-fresh` on `main` at `46663ccd58d3c97393565a3e928bda3589d6f528` names 6 cells (rc 1).
- [x] Re-render in the prescribed order: `make -s sync-registry`, `make -s sync-quant-catalog`, `make -s render-trend-list-matrix`, `make -s render-engine-skill-gap`, `make -s skills-validate` — all rc 0 (81 cases, 97 recorded Hub answers, 18 skills / 0 errors).
- [x] Prove the pair: `make -s check-trend-list-matrix` rc 0 and `make -s check-trend-list-fresh` rc 0 (fingerprint `8b5bb053568fd9f1`, registry `2026-12-03T19:29:20Z`).
- [x] Run the hermetic battery over the touched fixtures: `pytest tests/test_trend_list_matrix.py tests/test_hub_snapshot.py tests/test_post_merge_live_check.py tests/test_registry_sync_trend.py tests/test_trend_staleness_issue.py -q` rc 0.
- [x] Land the docs: `agent-wiki/2026-12-05-trend-matrix-repin-5936.md` + its `docs/changes.d/` row, `make -s check-docs` and `make -s changes-index` rc 0.
- [x] Gate sweep at the head: `make -s lint`, `check-wiring`, `check-context-policy`, `check-issue-bodies`, `check-architecture-census`, `openspec-validate NAME=trend-matrix-repin` rc 0.
- [x] Re-render the derived VRAM scope view after the registry moved: [vram-scope-view] wrote tests/fixtures/vram-scope-view.json rc 0 and [vram-scope-view] OK tests/fixtures/vram-scope-view.json rc 0 (the CI unit step python3 scripts/vram_scope_view.py --check
[vram-scope-view] OK tests/fixtures/vram-scope-view.json reddened on the previous head for exactly this reason).
