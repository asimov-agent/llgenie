# cell-build-routes-use-base-seam - tasks

- [x] `scripts/engine_image.py` gains `UNPUBLISHED_BASE_REF`, `CELL_BUILD_ROUTES` and `_no_unpublished_base_ref(text, route)`, applied at both build-context writes (`build_base`, `build`)
- [x] `tests/test_engine_image_base_seam.py` proves: the committed cells carry the internal pin, the seam removes it, the guard refuses raw cell text naming the route/line/issue, a registry-qualified base ref is allowed, the base route is guarded, every named route is a real function, and each route's source calls the guard
- [x] `agent-wiki/2026-12-03-cell-build-routes-use-base-seam.md` + `docs/changes.d/2026-12-03-cell-build-routes-use-base-seam.md` record the change and reference issue #5049
- [x] Verified before push: `pytest tests/test_engine_image_base_seam.py -q` rc=0, `make -s lint` rc=0, `make -s check-docs` rc=0, `make openspec-validate NAME=cell-build-routes-use-base-seam` rc=0, `make lane-preflight` rc=0
