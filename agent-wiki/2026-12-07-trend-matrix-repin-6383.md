# 2026-12-07 — trend matrix re-pin (#6383)

**Verified against the spec.** `openspec/changes/trend-matrix-repin-6383/specs/trend-list-freshness/spec.md`
keeps one requirement: when the live trend read disagrees with the committed matrix, the fixture set
is re-rendered in the prescribed order and both the hermetic and the live gate agree on the same
commit.

**What was measured.** On `main` at `2ef29b02c70ca8ac2b9c40c6f0f6b3f9db3cc4ae`
`make -s check-trend-list-fresh` (issue #2901) reported 20 disagreeing cells, every one of them
`Meta Llama 3.1 70B (Q4, MLX)`: the fixture recorded `smallest GGUF is 14 GB` where the live store
carries a 17 GB build, so the no-fit reason is wrong on every 48 GB VRAM row (cuda, rocm, vulkan,
metal, cpu at 8/32/60/64 GB RAM). The same drift reddened the network lane of the unit battery: run
47838568700 failed 20 `test_trend_list_matches_the_committed_matrix[*/48/*]` cells on exactly that
diff while `make -s check-trend-list-matrix` stayed green, because the hermetic gate replays
`tests/fixtures/hub-snapshot.json` (issue #1080) and the recorded answers were the stale ones.

**Key decisions.**

- The lane changes data only. No gate, target or code path moves; the fix is the render order the
  landing record already prescribes: `sync-registry` → `sync-quant-catalog` →
  `render-trend-list-matrix` → `render-engine-skill-gap` → `skills-validate` (see
  [[llgenie-documentation-maintainer]] and the freshness contract in
  [the trend-list staleness rule](agent-wiki/SCHEMA.md)).
- The Hub recordings move forward with the render, which is what makes the two gates agree: the
  hermetic replay can only be as fresh as the answers it recorded.
- `render-vram-scope-view` (issue #227) is re-rendered in the same batch; it was already consistent
  with the new registry snapshot, so the batch carries no diff there.

**Current status.** After the re-render: 81 cases, 97 recorded Hub answers, fingerprint
`8b5bb053568fd9f1`, registry `2026-12-03T19:29:20Z`, 93 catalogued models with 2186 quant links.
`make -s check-trend-list-fresh` reports "fresh: the fixture agrees with the live trending in all 81
cells", `pytest tests/test_trend_list_matrix.py -m network` reports 81 passed, and
`make -s skills-validate` reports 18 skills / 18 registry engines / 0 errors.

**Reading the printed fingerprint.** `make -s check-trend-list-fresh` reports the fingerprint as
`FINGERPRINT_KEY` — `scripts/trend_list_matrix.py:77`, the sha256 of the engine→variants signature,
not of the rendered rows. It therefore does not move when only a `why` string drifts; the drift is
found by `staleness_cells`, which compares the row content cell by cell. Detection is unaffected,
and this lane changes no code: it re-pins the rows the detector named.
