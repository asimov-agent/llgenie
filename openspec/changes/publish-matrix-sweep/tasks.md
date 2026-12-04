# Tasks

- [x] 1. Route `check --all` to `check_committed()` in `scripts/check_engine_pins_published.py::main()` (the #2190 fleet gate and the `[select]`/`[aged]` contract both come from that sweep)
- [x] 2. Add the publish-age census to `_probe()`: `PUBLISH_FRESHNESS_DAYS = 30`, `_ref_package()`, `published_at()`, `_live_version_index()`, `age_days()`, the `AGE-UNKNOWN` path, and the `[aged] <engine> <variant> <tag-suffix>` contract line — exit code unchanged by age
- [x] 3. Wire the `ENGINE_PINS_AGE` knob into `check_committed()` so only registry-liveness pays the version-index reads, with a warn-and-stay-off branch for a malformed value
- [x] 4. Assert the freshness window equals `engine-build.yml`'s `retention-days: 30`
- [x] 5. Parse `[aged]` before the dispatch step's green exit, share one `dispatch_sweep()` with the #2579 sweep, and bound the age sweep with `AGE_SWEEP_COOLDOWN_DAYS = 7` under the #2592 publisher guards
- [x] 6. Tests for every scenario above: 78 passed in `tests/test_check_engine_pins_published.py` (proven: `pytest tests/test_check_engine_pins_published.py -q` rc=0)
- [x] 7. Live census against the real registry: `[pins] publish age: 29 committed cell(s) measured against the 30-day window; oldest 21d (sglang/rocm) (issue #5873)`, rc=0 (proven: `ENGINE_PINS_ALIAS=1 ENGINE_PINS_AGE=1 make -s check-engine-pins-published ALL=1` rc=0)
- [x] 8. `make lint`, `make openspec-validate NAME=publish-matrix-sweep`, `make check-docs` and `make lane-preflight` all exit 0 on this tree
