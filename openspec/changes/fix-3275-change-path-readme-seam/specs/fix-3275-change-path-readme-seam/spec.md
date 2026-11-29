# fix-3275-change-path-readme-seam

## ADDED Requirements

### Requirement: matrix() accepts an injected README source

`scripts/model_engine_pick.py::matrix()` MUST accept `readme_path` and `readme_text` keywords and
thread them into its `trend_list()` call, exactly as `trend_list()` already threads them into
`card_order()` / `tier_rank()`. Passing neither MUST keep the current behaviour (today's vendored
README), so production output is byte-identical.

WHEN a caller passes a README via `readme_text`
THEN the matrix rows are ordered by that document's tier tables and no file read occurs.

#### Scenario: a tier-first README makes the MoE model the top row

- **Given** a synthetic registry whose MoE `qwen3.8-27b` is outranked by `qwen3-8b` on raw t/s,
  and a fixture README whose 16 GB tier lists the MoE first
- **When** `matrix()` is called with that README injected
- **Then** the first permutation is `qwen3.8-27b` and its URL is the largest quant that fits

- **Test:** `tests/test_pick_matrix.py::test_matrix_top_row_url_fits_vram_and_ram`

#### Scenario: the injection seam is discriminating, not a rubber stamp

- **Given** the same registry and a global-only README with no tier tables
- **When** `matrix()` is called with that README injected
- **Then** the top row differs from the tier-first result (`qwen3-8b` instead of `qwen3.8-27b`)

- **Test:** `tests/test_pick_matrix.py::test_matrix_readme_injection_discriminates_tier_order`

#### Scenario: the MoE quant still follows RAM with the injected README

- **Given** the injected tier-first README and a fixed 16 GB card
- **When** RAM is 32 GB versus 4 GB
- **Then** the top row stays the MoE model and its URL moves from Q8_0 to Q3_K_M

- **Test:** `tests/test_pick_matrix.py::test_matrix_binds_moe_quant_to_ram`

### Requirement: the honest-oracle test reads a stable document

The oracle that proves tier-local order is not the global "Most loved" order MUST read the
committed fixture README, not `data/trending-README.md`, which the weekly sync replaces. It MUST
still assert that a 16 GB tier exists, that product order equals the independently parsed tier
order, and that forcing the global order would change the result.

WHEN the vendored README has no evidence rows for any tier
THEN the oracle still tests its documented discrimination property against the fixture.

#### Scenario: sync cannot empty the oracle's premise

- **Given** a synced store whose README has only "no evidence" tier tables
- **When** the oracle test runs
- **Then** it parses the fixture's 16 GB tier and asserts the same exact order as the product

- **Test:** `tests/test_registry_sync_trend.py::test_ordering_oracle_discriminates_tier_local_from_global_readme_order`

### Requirement: the sync checkout has the history its gate reads

The `sync` job in `.github/workflows/registry-sync.yml` MUST check out `main` with `fetch-depth: 0`
so the pinned pre-#2517 commit `d8700c60e` used by the publish-order test is present in the clone.
A workflow test MUST fail on a shallow checkout rather than letting the sync gate redden on a
missing object.

WHEN the sync job's checkout step is parsed
THEN its `with.fetch-depth` is 0 and the full history is fetched.

#### Scenario: the pinned pre-#2517 commit is available

- **Given** the committed sync workflow
- **When** the checkout step is read
- **Then** `fetch-depth: 0` is present, and `git cat-file -e d8700c60e` can resolve in that clone

- **Test:** `tests/test_ci_publish_order.py::test_registry_sync_checkout_fetches_the_pinned_history`
