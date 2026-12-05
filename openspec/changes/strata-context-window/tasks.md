# strata-context-window — tasks

- [x] `scripts/strata_models.py` derives the trained window and the context ladder from the pinned `setup.py` and writes them per family in `extract()`
- [x] `family_window_problems()` requires a positive integer `context` on every family, and `check` runs it (drift is red, not silent)
- [x] `scripts/model_engine_pick.py` exposes `strata_context(family)` reading only the committed map
- [x] `data/strata_models.json` regenerated from the vendored pin, and `make check-strata-models` passes hermetically
- [x] `tests/test_strata_context_window.py` covers: committed map carries a window, shape rule rejects a missing/non-positive one, consumer reads it without a Hub call, source-derived value beats a literal, a source naming no window is refused
- [x] Docs: `docs/changes.d/2026-12-05-strata-context-window-243.md` fragment indexed by `make changes-index`, and an `agent-wiki` note naming issue #243 and the PR
- [x] Pre-push proofs at the head: `make check-strata-models` rc=0, `pytest tests/test_strata_context_window.py -q` rc=0, `make lint` rc=0, `make check-wiring` rc=0, `make openspec-validate NAME=strata-context-window` rc=0, `make lane-preflight` prints `preflight: OK`
