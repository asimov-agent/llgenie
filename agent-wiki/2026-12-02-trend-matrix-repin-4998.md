# Trend matrix re-pin: DeepSeek-V4-Flash 77 GB -> live Hub (issue #4998, PR #4999)

The drift is the same one the `ci-hf-live` staleness gate already ticketed as #3544
(marker `trend-staleness: aa6cc1a25aef`); #4998 was filed by hand from the failing run's
log. Both are closed by this PR so the marker issue cannot outlive the fix.

## Verified against the spec

`openspec/changes/trend-matrix-deepseek-v4-flash` — capability
`trend-list-freshness`. The change is a data re-pin only: no gate, test, or engine
behaviour touched. The committed matrix must equal `matrix()` on the vendored
registry (hermetic) and agree with the live trending build cell by cell.

## Measured symptom

`ci-hf-live` run 46807885493 on `main` head `c2b47a1845` failed
`test_trend_list_matches_the_committed_matrix[cuda/48/32]` and `[rocm/48/32]`:
committed pin "smallest GGUF is 77 GB", live build "smallest GGUF is 57 GB". The
run's own fingerprint line — `check-trend-list-matrix fingerprint 8b5bb053568fd9f1
for registry 2026-11-27T21:39:02Z` — is reproduced exactly by the re-render on this
branch.

## Key decisions

- Re-pin through the fixed render order (`sync-registry` -> `sync-quant-catalog` ->
  `render-trend-list-matrix` -> `render-engine-skill-gap` -> `skills-validate`), never
  by hand-editing a fixture string, so the recorded Hub answers stay the source of truth.
- Order matters: `sync-quant-catalog` must run after `sync-registry`, otherwise
  `check-quant-catalog` reports the catalog as rendered against the older registry stamp.

## Status

Gates run locally on the branch: `check-registry`, `check-quant-catalog`,
`check-trend-list-matrix`, `check-trend-list-fresh`, `skills-validate`,
`check-vram-scope-view` all rc=0; 81/81 cells fresh (fingerprint `8b5bb053568fd9f1`).
The same re-pin had to re-render `tests/fixtures/vram-scope-view.json`: its
`generated_utc` stamp lagged the registry it is derived from, which is the step
that reddened `ci-unit` in run 46811705727 (step 7/55). Awaiting CI on the PR.
