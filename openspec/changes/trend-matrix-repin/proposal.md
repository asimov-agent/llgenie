# trend-matrix-repin — proposal

Issue: [#5936](https://github.com/asimov-agent/llgenie/issues/5936) (produced by the `ci-hf-live` staleness leg, issue [#2901](https://github.com/asimov-agent/llgenie/issues/2901))

## Why

The committed trend matrix `tests/fixtures/trend-list-matrix.json` is a *recorded* answer: the
hermetic gate `make check-trend-list-matrix` replays `tests/fixtures/hub-snapshot.json`, so it stays
green long after the live trending moved. The live gate `make check-trend-list-fresh` (issue #2901)
caught the drift and filed it. Measured on `main` at `46663ccd58d3c97393565a3e928bda3589d6f528`:

```
$ make -s check-trend-list-fresh
[trend-staleness] FAIL 6 cell(s) disagree with the live trending:
[trend-staleness]   metal/16/32: changed gpt-oss-20b (… smallest GGUF is 11 GB > 6 GB … -> … 1 GB > 6 GB …)
… metal/16/60, metal/16/64, metal/24/32, metal/24/60, metal/24/64 (same model, same reason)
[trend-staleness] re-render with: make render-trend-list-matrix        # rc=1
```

The live trending now carries a 1 GB GGUF build of `gpt-oss-20b`, so on a 16 GB and a 24 GB metal
host the pick changes — six cells out of 81 name a model the live store no longer selects.

## What Changes

- Re-render the fixture pair from the live trending in the order the landing record prescribes:
  `make -s sync-registry` → `make -s sync-quant-catalog` → `make -s render-trend-list-matrix` →
  `make -s render-engine-skill-gap` → `make -s skills-validate`, and re-render the VRAM scope view
  (`make -s render-vram-scope-view`) that the same registry feeds, because `check-vram-scope-view`
  compares a derived fixture and reddens when the registry moves underneath it.
- Commit the refreshed `data/models.json`, `data/posts.json`, `data/measurements.json`,
  `data/trending-README.md`, `data/trending-quant-catalog.json`, `data/engine-skill-gap.json` and
  the three fixture files (`trend-list-matrix.json`, `hub-snapshot.json`,
  `quant-catalog-hub-snapshot.json`, `readme-link-answers.json`, `trending-quant-catalog.json`) so
  the hermetic replay and the live read agree on the same commit.
- No gate, target or code path changes: the fix is data, in the fixed render order.

## Benefits

- `make check-trend-list-fresh` exits 0 on the head, so the `ci-hf-live` battery stops carrying a
  named drift it already ticketed.
- The hermetic matrix and the live trending agree at one commit instead of drifting apart, which is
  the failure mode that burned six consecutive `ci-hf-live` runs before #2900 re-pinned the matrix.
