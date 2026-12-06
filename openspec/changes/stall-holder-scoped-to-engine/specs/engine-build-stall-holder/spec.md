# engine-build-stall-holder

## MODIFIED Requirements

### Requirement: a stalled push run's FAIL line names the concurrency-group holder

When `engine_build_trigger.py` dispatches a `push=true` engine-build run and, at its deadline, the
awaited run is still `pending`/`queued` with zero jobs (blocked behind the `engine-build-push`
concurrency group), the FAIL line MUST name the in-progress holder run **of the cell's own engine**,
flag the run **STALLED**, and state that a re-dispatch queues behind the same gate — it MUST NOT be
a bare `concluded queued/None`, and it MUST NOT blame a run of a different engine (issue #6180).

The holder's engine is read from the dispatched run's producer JOB names (`engine-build-<engine>-<arch>`),
because `inputs` is null for dispatched runs on both the list and the single-run endpoint. A run whose
producer job has not materialised yet is unknown, and an unknown engine keeps its queue position as the
fallback.

WHEN a `push=true` dispatch's awaited run has not materialised a job by the deadline AND an in-progress
`engine-build` run of THIS engine holds the group
THEN the FAIL line includes `STALLED behind engine-build-push group holder run <id>` and names the
engine whose publish queue that run is holding.

WHEN the only in-progress `engine-build` run belongs to a DIFFERENT engine
THEN the FAIL line does not name it as this cell's holder.

#### Scenario: a same-engine holder is named with its engine

- **Given** a `push=true` dispatch whose awaited run stays `pending`, and run `55` in progress whose jobs include `engine-build-llama.cpp-cuda`
- **When** the trigger reaches its deadline poll for the llama.cpp rocm cell
- **Then** the FAIL line flags **STALLED**, names `holder run 55`, and says it is the run holding llama.cpp's publish queue
- **Test:** `tests/test_engine_build_trigger.py::test_a_same_engine_holder_is_named_and_bound_to_that_engine`
  drives the fake `gh` with `holder_jobs={"55": ["guard", "matrix", "engine-build-llama.cpp-cuda"]}` and asserts both phrases on the printed verdict

#### Scenario: another engine's in-progress build is not this cell's holder

- **Given** a llama.cpp cell whose awaited run stays `pending`, and the only in-progress engine-build run `55` whose jobs are `engine-build-ollama-cpu`
- **When** the trigger reaches its deadline poll
- **Then** the FAIL line does not name `holder run 55`, and the cell is still reported FAIL with `MISSING VARIANT`
- **Test:** `tests/test_engine_build_trigger.py::test_a_cell_is_never_blamed_on_another_engine_in_progress_build`
  asserts `"holder run 55" not in printed` while the FAIL and MISSING VARIANT lines are present

#### Scenario: the holder engine is read from the producer job names

- **Given** an in-progress dispatch `55` whose jobs include `engine-build-llama-cpp-prism-vulkan` and a dispatch `56` whose only job is `guard`
- **When** the trigger asks which engine each holder is building
- **Then** `55` reports `llama-cpp-prism` and `56` reports the empty string (unknown)
- **Test:** `tests/test_engine_build_trigger.py::test_the_holder_engine_is_read_from_the_producer_job_names`
  calls `ebt._run_engine` directly against the fake jobs endpoint

#### Scenario: a holder three pages deep is still found (unchanged)

- **Given** a paged run list whose page 3 holds the in-progress dispatch `8` and no producer job has materialised for it
- **When** the trigger scans for the holder of a `surogate` cell
- **Then** the scan reads pages 1 through 4 and names `8` as the holder
- **Test:** `tests/test_engine_build_trigger.py::test_the_push_group_holder_is_found_deep_in_the_workflow_list`
  passes the engine to `_push_group_holder` and asserts the holder id and the pages read
