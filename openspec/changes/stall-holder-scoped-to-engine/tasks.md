# Tasks: stall holder scoped to the engine (#6180)

- [x] Read `_push_group_holder` and confirm it is unscoped (no engine/arch/push filter) — proven: `scripts/engine_build_trigger.py:647-654` at `origin/main` `e8e194fd3` names the oldest in-progress dispatch for every cell
- [x] Measure the engine signal the API actually carries — proven: `gh api repos/asimov-agent/llgenie/actions/runs/47579455586 --jq .inputs` returns `null`, and its jobs list carries `engine-build-llama.cpp-cuda`
- [x] Add `_run_engine(repo, gh, run_id)` reading the engine from producer job names — proven: `pytest tests/test_engine_build_trigger.py::test_the_holder_engine_is_read_from_the_producer_job_names` rc=0
- [x] Scope `_push_group_holder(repo, gh, engine)` to the cell's engine, keeping the unknown-engine fallback — proven: `pytest tests/test_engine_build_trigger.py::test_a_cell_is_never_blamed_on_another_engine_in_progress_build` and `::test_a_same_engine_holder_is_named_and_bound_to_that_engine` rc=0
- [x] Cache the holder per engine in `_await_cells` so a sweep reads each engine once — proven: `pytest tests/test_engine_build_trigger.py` rc=0 (61 passed)
- [x] Name the engine in the STALLED message — proven: the same two tests assert "the run holding llama.cpp's publish queue" in the printed verdict
- [x] Give `_fake_gh` a jobs stub so the scoping runs against real JSON — proven: `pytest tests/test_engine_build_trigger.py -q` rc=0, 61 passed, 1.17 s
- [x] `make openspec-validate NAME=stall-holder-scoped-to-engine` passes — proven: rc=0 at the commit that carries this change
