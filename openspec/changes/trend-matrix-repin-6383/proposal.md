## Why

Issue #6383: the committed trend matrix `tests/fixtures/trend-list-matrix.json` no longer agrees with
the LIVE Hugging Face trending the pick reads. `make -s check-trend-list-fresh` (issue #2901) on
`main` at `2ef29b02c70ca8ac2b9c40c6f0f6b3f9db3cc4ae` reported 20 disagreeing cells, all of them
`Meta Llama 3.1 70B (Q4, MLX)`: the fixture records `smallest GGUF is 14 GB`, the live store now
offers a 17 GB build, so the no-fit reason is wrong for every 48 GB VRAM row (cuda, rocm, vulkan,
metal, cpu at 8/32/60/64 GB RAM). The same drift reddened the network lane of the unit battery:
`make test-unit-network` at run 47838568700 failed 20 of the
`test_trend_list_matches_the_committed_matrix[cuda|rocm|vulkan|metal|cpu/48/*]` cells with exactly
that 14 GB vs 17 GB diff, while the hermetic gate stayed green because it replays
`tests/fixtures/hub-snapshot.json` (issue #1080). A matrix pinned against a stale snapshot is a
wrong answer in the README, in the pick, and in the gate that is supposed to catch it.

## What Changes

- The committed trend matrix is re-rendered from the live trending through the landing order the
  record already prescribes: `sync-registry` → `sync-quant-catalog` → `render-trend-list-matrix` →
  `render-engine-skill-gap` → `skills-validate`.
- The Hub recordings that the hermetic replay reads (`tests/fixtures/hub-snapshot.json`,
  `tests/fixtures/quant-catalog-hub-snapshot.json`) and the quant catalog (`data/trending-quant-catalog.json`
  plus its fixture twin) move forward with the render, so the hermetic gate and the live gate agree
  on the same commit.
- The derived VRAM scope view is re-rendered in the same batch (issue #227); it was already
  consistent, so the batch carries no diff there.

## Impact

- Affected specs: `trend-list-freshness` (MODIFIED requirement re-validated).
- Affected code: data fixtures only — `tests/fixtures/trend-list-matrix.json`,
  `tests/fixtures/hub-snapshot.json`, `tests/fixtures/quant-catalog-hub-snapshot.json`,
  `tests/fixtures/trending-quant-catalog.json`, `data/trending-quant-catalog.json`. No gate, target
  or code path moves.
