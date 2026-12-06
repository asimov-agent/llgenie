# Engine bump image fan-out — a wave bound is the chain its own engine queues behind

## MODIFIED Requirements

### Requirement: A fan-out cell's wait bound is queue-aware and stays inside the trigger job window

When more than one cell dispatches, the trigger SHALL bound each cell's wait by
`min(FANOUT_MAX_MINUTES, max(cell budget, the chain of that cell's engine))` — the publishes its own
engine queues behind, not the sum of every engine in the wave — where `FANOUT_MAX_MINUTES` is below the
dispatched trigger job's own timeout, so the script ends the wait and names the stall instead of the job
being cancelled mid-await. A single dispatching cell SHALL keep its class bound, and an explicit
`--wait-min` SHALL keep that exact bound for every cell.

#### Scenario: A cell is bounded by its engine's chain

Given a wave whose cells are `llama.cpp/cpu`, `llama.cpp/cuda`, `llama.cpp/rocm` and `llama.cpp/vulkan`
with budgets 60, 60, 150 and 60
When the trigger computes each cell's await bound
Then every llama.cpp cell is bound at 330 minutes, the sum of llama.cpp's own publishes
And the bound stays below the trigger job's timeout so the verdict is reported, not truncated
- **Test:** `test_a_cell_is_bound_by_its_own_engine_chain_and_the_ceiling_sits_below_the_job_window`

#### Scenario: A cell of a different engine is not bound by the whole wave

Given a wave that dispatches `llama.cpp/cpu`, `llama.cpp/rocm` and `sglang/cuda`
When the fan-out line is printed and the bounds are computed
Then the two llama.cpp cells are awaited at 210 minutes and `sglang/cuda` at its 60-minute class budget
And the line names the number of engine chains and the longest chain
- **Test:** `test_a_two_engine_wave_bounds_each_cell_by_its_own_chain`

#### Scenario: An unbounded chain is capped at the ceiling

Given a cell whose engine chain exceeds `FANOUT_MAX_MINUTES`
When its bound is computed
Then the bound is `FANOUT_MAX_MINUTES`, not the raw chain
And the ceiling is below the trigger job's `timeout-minutes`
- **Test:** `test_a_cell_is_bound_by_its_own_engine_chain_and_the_ceiling_sits_below_the_job_window`

#### Scenario: An explicit override is not widened

Given a caller who passes `--wait-min`
When the wave's bounds are computed
Then every cell is awaited on exactly that bound
- **Test:** `test_wait_min_override_applies_to_every_arch`
