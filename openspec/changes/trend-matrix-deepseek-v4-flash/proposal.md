# Change: re-pin the committed trend matrix to the live trending build

## Why

`ci-hf-live` is red on `main`. Run 46807885493 (head `c2b47a1845`) fails
`test_trend_list_matches_the_committed_matrix[cuda/48/32]` and
`[rocm/48/32]`: the committed fixture says DeepSeek-V4-Flash's smallest GGUF is
77 GB while the live Hub build reports 57 GB. That is the fixture-vs-live drift
shape recorded in AGENTS.md (the same class as issue #2900): the battery is not
broken, the pinned data behind it is stale. Per the post-merge live-verification
rule, a red `ci-hf-live` naming trend drift is answered by a data refresh filed
as its own issue, not by re-running the lane.

## What Changes

- Refresh the vendored trending data through the fixed render order:
  `make -s sync-registry` -> `make -s sync-quant-catalog` ->
  `make -s render-trend-list-matrix` -> `make -s render-engine-skill-gap` ->
  `make -s skills-validate`.
- The committed `tests/fixtures/trend-list-matrix.json`,
  `tests/fixtures/hub-snapshot.json`, `tests/fixtures/quant-catalog-hub-snapshot.json`,
  `tests/fixtures/readme-link-answers.json`, `tests/fixtures/trending-quant-catalog.json`
  and the `data/` mirrors are rewritten from the live Hub, so the committed matrix
  matches the live matrix cell by cell.
- The derived `tests/fixtures/vram-scope-view.json` is re-rendered from the new
  stamp: `ci-unit`'s `check-vram-scope-view` refuses a fixture whose
  `generated_utc` predates the vendored registry (run 46811705727, step 7/55),
  so a re-pin that leaves it behind reddens the battery for a second reason.
- No gate, test, or engine behaviour changes. This is a data re-pin only.

## Impact

- Affected specs: `trend-list-freshness` (new capability).
- Affected code: generated fixtures and `data/` mirrors only.
- Affected CI: `ci-hf-live` and `check-trend-list-fresh` go from red to green.
