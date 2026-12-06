# Change: scope the stall holder to the engine the cell is queued behind

## Why

Issue #6180. `_push_group_holder` returns the oldest in-progress `engine-build` dispatch anywhere in
the repo and every cell of the wave prints it as its holder. On PR #6152 (head `dc989b2791d8`) all 27
cells printed the same holder — run 47579455586, a llama.cpp-cuda producer — so an sglang, ollama or
vllm cell was reported as stalled behind a build it never queued behind. Since issue #6179 keys the
publish group per engine, the holder a cell waits on is by definition a run of the SAME engine; the
scoping is what makes the stall evidence usable. `inputs` is null on dispatched runs (measured on run
47579455586 on both the list and the single-run endpoint), so the engine is read from the producer's
JOB names, which the matrix names `engine-build-<engine>-<arch>`.

## What Changes

- **MODIFIED**: the push-group holder lookup is scoped to the cell's engine. A run whose producer job
  has not materialised yet stays the fallback (unknown engine is not a different engine), so the
  #5045/#5044 deep-list behaviour is unchanged.
- The STALLED message names the engine whose publish queue the holder is holding.
- `_fake_gh` in the trigger tests can answer the jobs endpoint with real producer job names, so the
  scoping is exercised against real JSON rather than a mock assertion.

## Impact

Affected capabilities: `engine-build-stall-holder`. Affected code:
`scripts/engine_build_trigger.py` (`_run_engine`, `_push_group_holder`, the per-engine holder cache in
`_await_cells`, the STALLED message), `tests/test_engine_build_trigger.py` (three new tests, one
updated, a jobs stub in `_fake_gh`). No workflow file changes.
