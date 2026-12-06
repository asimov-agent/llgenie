# Spec delta: fix-top-tier-fit-floor

## ADDED Requirements

### Requirement: the top-tier quality floor is relative to the pool being fitted

`discover_top_tier` MUST derive the "not a toy quant" floor from the memory the launch is fitting into, not
from a constant alone. The floor is the smaller of `MIN_TOP_TIER_GB` and `TIER_FLOOR_POOL_FRAC` of the pool's
weight space, where weight space is the pool minus the ONE reserve (`reserve_bytes`) minus the KV reserve.
The floor MUST therefore always be strictly below the weight space, so the admissible band is never empty.

#### Scenario: a card too small to reach the constant floor lowers it

- **Given** an 8 GiB pool, the 3 GiB reserve floor and a 1 GiB KV reserve (4 GiB of weight space)
- **When** the fit floor for that pool is computed
- **Then** the floor is 3 GiB, strictly below the weight space, not the unreachable 4 GiB constant
- **Test:** `tests/test_llgenie_serve.py::test_fit_floor_is_relative_to_the_pool`

#### Scenario: a card big enough keeps the documented floor

- **Given** a 48 GiB pool with the same reserve and KV headroom
- **When** the fit floor for that pool is computed
- **Then** the floor is `MIN_TOP_TIER_GB` (4 GiB)
- **Test:** `tests/test_llgenie_serve.py::test_fit_floor_is_relative_to_the_pool`

#### Scenario: no pool size produces an empty band

- **Given** every pool from 4 GiB to 512 GiB, each measured against its own reserve
- **When** the floor and the weight space are compared
- **Then** every pool that has weight space has a floor strictly below it
- **Test:** `tests/test_llgenie_serve.py::test_fit_floor_leaves_a_non_empty_band_for_every_pool`

### Requirement: the quality filter and the fit gate use the same weight space

`discover_top_tier` MUST reject a file that does not fit (`size + reserve + kv_reserve <= pool`) and MUST
only offer a file at or above the pool-relative floor, computing both from the same reserve so one launch
cannot answer "does it fit" twice with different numbers.

#### Scenario: a quant that does not fit is dropped

- **Given** a 12 GiB pool, a 3 GiB reserve and a 1 GiB KV reserve, and a provider whose only file is a 29 GiB Q8
- **When** top-tier discovery runs against that provider
- **Then** no candidate is returned for it
- **Test:** `tests/test_llgenie_serve.py::test_fit_gate_rejects_too_big_model`

#### Scenario: the biggest quant the card can hold is offered on a small card

- **Given** an 8 GiB pool whose only top-tier files are 4.9 GiB (does not fit) and 3.9 GiB (fits)
- **When** top-tier discovery runs against that provider
- **Then** the 3.9 GiB file is offered and the 4.9 GiB file is not
- **Test:** `tests/test_llgenie_serve.py::test_small_pool_offers_the_largest_quant_that_fits`

### Requirement: a run that finds nothing reports the arithmetic

When top-tier discovery finds no candidate, the CLI MUST print the card size, the reserve, the KV reserve,
the resulting weight space and the largest file it saw but rejected, so "nothing fits" names its cause
instead of leaving the reader to guess between a small card and an empty Hub response.

#### Scenario: nothing fits the pinned card

- **Given** a stub provider whose files are all larger than the weight space of an 8 GiB pool
- **When** discovery runs and returns no candidate
- **Then** the printed line names the card, the reserve, the KV reserve, the weight space and the largest file seen
- **Test:** `tests/test_llgenie_serve.py::test_nothing_fits_prints_the_arithmetic`

### Requirement: the live acceptance test proves the listed rows fit the pinned card

`tests/test_top_tier_acceptance.py` MUST keep the live, unmocked family dry run and assert that every row it
lists satisfies the fit gate against the pinned card, and it MUST print the full stdout when the assertion
fails.

#### Scenario: every listed candidate fits the pinned 8 GiB card

- **Given** the real Hugging Face `qwen` family and an 8 GiB card pinned through `LLAMA_RAM_BYTES`
- **When** the real launcher runs the `--download-top-tier --family qwen --dry` preview
- **Then** at least one row is listed and every row satisfies `size + reserve + kv_reserve <= 8 GiB`
- **Test:** `tests/test_top_tier_acceptance.py::test_family_dry_run_known_lowend_one_provider`
