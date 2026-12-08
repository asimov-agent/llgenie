## 1. Measure the drift

- [x] `make -s check-trend-list-fresh` on `origin/main` at `2ef29b02c70ca8ac2b9c40c6f0f6b3f9db3cc4ae`
  reports 20 disagreeing cells, all `Meta Llama 3.1 70B (Q4, MLX)`: recorded `smallest GGUF is 14 GB`,
  live `smallest GGUF is 17 GB`.

## 2. Re-render the fixture set in the landing order

- [x] `make -s sync-registry` and `make -s sync-quant-catalog` run on the lane tree; the registry
  snapshot moves to `generated_utc=2026-12-03T19:29:20Z`, 120 models, 816 catalog links validated.
- [x] `make -s render-trend-list-matrix` writes
  `tests/fixtures/trend-list-matrix.json` (81 cases) and `tests/fixtures/hub-snapshot.json`
  (97 Hub answers); `make -s render-engine-skill-gap` and `make -s skills-validate` follow
  ("18 skills, registry 18 engines, 0 error(s)").

## 3. Verify both gates on the rendered tree

- [x] `make -s check-trend-list-fresh` reports "fresh: the fixture agrees with the live trending in
  all 81 cells (fingerprint 8b5bb053568fd9f1)".
- [x] `~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_trend_list_matrix.py -m network -q`
  reports "81 passed, 7 deselected in 21.26s" — the 20 cells that failed in run 47838568700 pass.
- [x] `make -s check-trend-list-matrix` and `make -s check-vram-scope-view` exit 0 on the same tree.
