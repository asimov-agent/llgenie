# engine-publish-cadence

## ADDED Requirements

### Requirement: the weekly engine lane sweeps the whole matrix
When `engine-bump.yml` runs on its `schedule` trigger, it MUST start the full-matrix publish sweep
in `engine-build.yml` — one dispatch, no engine or arch narrowing, `push=true` — so every cell of
`scripts/engine_image.py::matrix()` gets a publish inside the artifact retention window once a week.
A dispatch of the bump lane MUST keep its narrow shape and MUST not pay for the sweep.

#### Scenario: a scheduled bump run sweeps the matrix
- **Given** an `engine-bump.yml` run whose event is `schedule`
- **When** the whole-matrix job runs
- **Then** exactly one `engine-build.yml` dispatch is made with `push=true` and empty engine/arch
- **Test:** `tests/test_engine_bump_whole_matrix.py::test_the_scheduled_lane_dispatches_one_full_matrix_sweep`

#### Scenario: a human dispatch of one engine stays narrow
- **Given** an `engine-bump.yml` run whose event is `workflow_dispatch`
- **When** the whole-matrix job is evaluated
- **Then** the job is skipped and no dispatch is made
- **Test:** `tests/test_engine_bump_whole_matrix.py::test_a_dispatch_run_skips_the_whole_matrix_job`

#### Scenario: the sweep is one dispatch, not one per cell
- **Given** the whole-matrix job's run script
- **When** it is read
- **Then** it names a single `gh workflow run engine-build.yml` with no `-f engine=` narrowing
- **And** it does not loop over the matrix emitting per-cell dispatches
- **Test:** `tests/test_engine_bump_whole_matrix.py::test_the_sweep_is_coalesced_not_a_per_cell_pump`

### Requirement: the sweep job is bounded and scoped
The whole-matrix job MUST declare the `actions: write` permission it uses, MUST carry a bounded
`timeout-minutes`, and MUST print the cell count it is sweeping so a reviewer can see the scope of
the wave it started.

#### Scenario: the job declares the scope it uses
- **Given** the whole-matrix job
- **When** its permissions are read
- **Then** `actions` is `write`
- **Test:** `tests/test_engine_bump_whole_matrix.py::test_the_whole_matrix_job_declares_actions_write`

#### Scenario: the job has a ceiling
- **Given** the whole-matrix job
- **When** its timeout is read
- **Then** `timeout-minutes` is present and finite
- **Test:** `tests/test_engine_bump_whole_matrix.py::test_the_whole_matrix_job_has_a_timeout`
