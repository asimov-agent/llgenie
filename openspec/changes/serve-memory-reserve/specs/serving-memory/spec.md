# Serving Memory Specification

## ADDED Requirements

### Requirement: Every fit decision uses one memory reserve

The launch path SHALL compute the memory it must keep free through a single function, so
the fit gate and the emitted serving flags agree. The reserve is the measured headroom,
floored at `OS_OVERHEAD`, and never more than half of the pool being fitted into - the
clamp may not push the reserve below that floor.

#### Scenario: A measured host uses its measured headroom

- **GIVEN** a host where the headroom is measured as 6 GiB (`LLGENIE_HEADROOM_BYTES`)
- **AND** a 16 GiB card holding 8 GiB of weights
- **WHEN** `context_kv_budget_bytes`, `gpu_offload_layers` and `kv_quant_for` are asked
- **THEN** each of them subtracts 6 GiB, not the flat 3 GiB constant

#### Scenario: An unmeasured host keeps today's number

- **GIVEN** a host with no headroom measurement available
- **WHEN** the reserve is computed for a 16 GiB card
- **THEN** the reserve is exactly `OS_OVERHEAD` (3 GiB)
- **AND** every existing budget test still produces the same value

#### Scenario: A pool never reserves more than half of itself

- **GIVEN** a measured headroom of 10 GiB
- **WHEN** the reserve is computed for an 8 GiB pool
- **THEN** the reserve is 4 GiB, half the pool
- **AND** the launch is not refused by a reserve larger than the memory it fits into

#### Scenario: A pool smaller than the floor keeps the floor

- **GIVEN** a measured headroom of 10 GiB and a 2 GiB card
- **WHEN** the reserve is computed for that card
- **THEN** the reserve is `OS_OVERHEAD`, not the 1 GiB the half-pool clamp would give
- **AND** `gpu_offload_layers` for a 5.93 GB, 65-layer model on that card returns 0
- **Test:** tests/test_kv_quant_bytes.py::test_a_pool_smaller_than_the_floor_still_keeps_the_floor
  and tests/test_kv_quant_bytes.py::test_a_card_smaller_than_the_floor_offloads_no_layers
