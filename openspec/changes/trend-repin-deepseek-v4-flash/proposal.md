# Proposal: trend-repin-deepseek-v4-flash

## Why

The committed trend matrix `tests/fixtures/trend-list-matrix.json` no longer agrees with the LIVE
Hugging Face trending: `make check-trend-list-fresh` on `main` reports 2 stale cells (drift
fingerprint `aa6cc1a25aef`, issue #3544):

- `cuda/48/32`: DeepSeek-V4-Flash pinned at a 77 GB smallest GGUF; the live trending build reports
  57 GB for that model on the same host budget (65 GB).
- `rocm/48/32`: same cell, same model, same drift.

Because the hermetic contract check replays the recorded Hub answers, the fixture matches its own
recording while the live read disagrees — exactly the drift shape that burned six consecutive
`ci-hf-live` runs before the last re-pin (#2900). `ci-hf-live` is therefore red on `main`
independently of the secret-history lane.

## What Changes

- Re-render the trend matrix from the live trending through the fixed order named in AGENTS.md:
  `make -s sync-registry` → `make -s sync-quant-catalog` → `make -s render-trend-list-matrix` →
  `make -s render-engine-skill-gap` → `make -s skills-validate`.
- The re-render rewrites `tests/fixtures/trend-list-matrix.json` and the Hub answers it read into
  `tests/fixtures/hub-snapshot.json`, so the hermetic check and the live read agree on the same
  commit.
- Record the landing in `agent-wiki/` and `docs/changes.d/`, indexed by `make -s changes-index`.

## Impact

- `make -s check-trend-list-fresh` exits 0 (no stale cells), turning the `ci-hf-live` staleness
  step green on `main` after merge.
- No code logic changes: this is a data re-pin only, exactly the route #3057/#2901 defined.

Not covered: nothing else. The staleness detection already shipped in the #2901 lane; this change
only re-pins the cells named by issue #3544.
