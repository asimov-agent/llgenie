# The stall holder is scoped to the engine it actually holds (issue #6180)

**Issue:** https://github.com/asimov-agent/llgenie/issues/6180 · **Branch:** `feat/stall-holder-scoped-to-engine`
**OpenSpec change:** `openspec/changes/stall-holder-scoped-to-engine` (capability `engine-build-stall-holder`)

## What was wrong

`_push_group_holder(repo, gh)` returned `min(ids)` over every in-progress `workflow_dispatch`
engine-build run in the repo. Every cell of a wave therefore printed the same holder. Measured on PR
https://github.com/asimov-agent/llgenie/pull/6152 (head `dc989b2791d8`): the 27 cells of the fleet
bump all blamed run 47579455586 — a llama.cpp-cuda producer — including sglang, ollama and vllm cells
that were not queued behind it. With issue #6179 keying the publish group per engine, the holder a cell
waits on is by definition a run of its own engine.

## What was verified

- `gh api repos/asimov-agent/llgenie/actions/runs/47579455586 --jq .inputs` returns `null`, and the
  same is true on the run LIST endpoint: `inputs` is not a usable engine signal. The jobs endpoint
  does carry it — job names are `engine-build-<engine>-<arch>` (`engine-build-llama.cpp-cuda`).
- `_run_engine(repo, gh, run_id)` reads the engine from those job names. `llama-cpp-prism-vulkan`
  resolves to `llama-cpp-prism`; a run with only a `guard` job resolves to `""` (unknown).
- `_push_group_holder(repo, gh, engine)` returns the first in-progress run of that engine; a run whose
  producer job has not materialised is kept as the fallback, so #5045/#5044 deep-list discovery is
  unchanged.
- `_await_cells` caches the holder per engine (`holders: dict[str, str]`), so a sweep reads each engine
  once instead of once per pending cell.
- The STALLED line now reads `... holder run 55 (the run holding llama.cpp's publish queue, issue
  #6180; that holder must conclude or be owner-cancelled; ...)`, keeping the phrase older
  assertions match.

## Tests

`tests/test_engine_build_trigger.py` — 61 passed in 1.17 s. New: `test_the_holder_engine_is_read_from_the_producer_job_names`,
`test_a_cell_is_never_blamed_on_another_engine_in_progress_build`,
`test_a_same_engine_holder_is_named_and_bound_to_that_engine`; `_fake_gh` gained `holder_jobs` so the
jobs endpoint answers with real producer names.

## Status

Implemented in worktree `llgenie-wt/stall-holder` on `feat/stall-holder-scoped-to-engine`; gates green
before push. The live wave still needs #6181 and #6182 to land for the holder scan to describe the
per-engine groups.
