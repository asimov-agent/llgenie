## ADDED Requirements

### Requirement: The expert-residency flags are derived from the same room arithmetic as the cache

llgenie SHALL derive Strata's `--resident-budget-gib`, `--vram-reserve-mib`, `--mmap-experts`
and `--kv-resident` from the placement decision that chooses the KV type, using the engine's
own numbers at the pin (13 attention layers, `fp16 2112 / int8 1056 / q4_0 576 / k8v4 816`
bytes per token per layer, the 250 MiB runtime, the 802 MiB draft layer and the 700 MiB
reserve), and SHALL never bake those numbers into the frozen params.

#### Scenario: The expert budget is the RAM left after the cache

- **GIVEN** a 16 GiB card and a 62 GiB host with the `int8` cache streamed to RAM
- **WHEN** the KV placement is resolved
- **THEN** `resident_budget_gib` is the host RAM minus the 4 GiB headroom minus the bytes the
  streamed cache already claims
- **AND** that number is the value `--resident-budget-gib` is asked to carry
- **Test:** `tests/test_context_policy.py::test_expert_budget_is_the_ram_left_after_the_cache`

#### Scenario: Weights that do not fit RAM put the experts on disk

- **GIVEN** 70.63 GiB of weights on a 62 GiB host
- **WHEN** the KV placement is resolved
- **THEN** `mmap_experts` is set, the same rule that makes `--low-ram` `mmap`
- **AND** when the weights fit, no `--mmap-experts` flag is emitted
- **Test:** `tests/test_context_policy.py::test_oversized_weights_put_the_experts_on_disk`

#### Scenario: A card-resident cache raises the reserve the engine must keep

- **GIVEN** a 24 GiB card whose room holds the cache resident
- **WHEN** the KV placement is resolved
- **THEN** `vram_reserve_mib` is the engine's 700 MiB plus the MiB of cache sitting on the card
- **AND** when the cache streams to RAM, llgenie emits nothing and the engine's own 700 MiB
  default is what the room calculation assumed
- **Test:** `tests/test_context_policy.py::test_a_card_resident_cache_raises_the_reserve`

#### Scenario: Resident KV cells never go below the engine's minimum

- **GIVEN** a card with room left after the cache and `int8` chosen
- **WHEN** the resident KV cells are derived
- **THEN** `kv_resident` is the number of cells the remaining card room holds, never below the
  engine's 20480
- **AND** when the remaining room cannot hold 20480 cells, llgenie emits no `--kv-resident`
  at all rather than a value the engine rejects
- **Test:** `tests/test_context_policy.py::test_resident_kv_cells_floor_at_the_engine_minimum`

#### Scenario: The frozen launch carries the indirection, not a number

- **GIVEN** `containers/engines/params/strata.json` generated from the skill
- **WHEN** the launch strings are read
- **THEN** they contain `${LLGENIE_RESIDENT_BUDGET:+--resident-budget-gib $LLGENIE_RESIDENT_BUDGET}`
- **AND** they contain no baked `--resident-budget-gib 58`
- **Test:** `tests/test_context_policy.py::test_frozen_launch_carries_the_residency_indirection`

### Requirement: A documented launch flag must be emitted, not exempted

The skill that documents a residency flag SHALL emit it from the derived decision rather than
marking it `(operator-only)`, and the flag gate SHALL find every documented Strata flag in the
generated params.

#### Scenario: Strata's residency flags are no longer exempt

- **GIVEN** the Strata skill's hardware section after the derivation
- **WHEN** `make check-engine-skill-flags` runs
- **THEN** no Strata flag is reported as operator-only
- **AND** the gate exits 0
- **Test:** `tests/test_context_policy.py::test_strata_residency_flags_are_emitted_not_exempt`
