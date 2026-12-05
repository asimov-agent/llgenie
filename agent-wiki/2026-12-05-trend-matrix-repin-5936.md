# 2026-12-05 — trend matrix re-pin (#5936)

**Verified against the spec.** `openspec/changes/trend-matrix-repin/specs/trend-list-freshness/spec.md`
adds one requirement: when the live trend read disagrees with the committed matrix, the fixture pair
is re-rendered in the prescribed order and both gates agree on the same commit.

**What was measured.** On `main` at `46663ccd58d3c97393565a3e928bda3589d6f528`
`make -s check-trend-list-fresh` (issue #2901) reported 6 disagreeing cells, all `gpt-oss-20b` on the
metal 16 GB and 24 GB rows: the fixture recorded an 11 GB GGUF where the live store now carries a
1 GB build, so the pick changes for those hosts. Fingerprint before the fix: `ede8d03b9797` (the
marker the staleness producer writes).

**Key decisions.**

- The lane changes data only. No gate, target or code path moves; the fix is the render order the
  landing record already prescribes: `sync-registry` → `sync-quant-catalog` →
  `render-trend-list-matrix` → `render-engine-skill-gap` → `skills-validate`.
- The registry snapshot came forward with the render (`generated_utc` 2026-11-27 → 2026-12-03,
  120 models), which is what the drift was: a matrix pinned against a stale snapshot.
- Hermetic proof stays the replay of `tests/fixtures/hub-snapshot.json`
  (`make check-trend-list-matrix`, issue #1080); the live read (`check-trend-list-fresh`) is the
  freshness half and is not substituted for it.

**Current status.** After the re-render: 81 cases, 97 recorded Hub answers, fingerprint
`8b5bb053568fd9f1`, registry `2026-12-03T19:29:20Z`; `make -s check-trend-list-matrix` and
`make -s check-trend-list-fresh` both exit 0, and `make -s skills-validate` reports 18 skills / 18
registry engines / 0 errors. Issue #5936's acceptance boxes are ticked with these measurements at the
branch head.

**Follow-up found by CI.** The `ci-unit` battery also compares `tests/fixtures/vram-scope-view.json`,
a fixture derived from the registry. Once the registry was re-synced, that comparison reddened
(`[vram-scope-view] tests/fixtures/vram-scope-view.json is stale. Run make render-vram-scope-view.`),
so the same render order now includes `make -s render-vram-scope-view`; both gates are rc 0 on the head.
