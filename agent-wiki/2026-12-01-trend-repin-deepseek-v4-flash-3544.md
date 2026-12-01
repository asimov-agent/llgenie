# Trend re-pin: DeepSeek-V4.1-Flash in the cuda/rocm 48 GB cells (issue #3544)

## What was verified against the spec

`make check-trend-list-fresh` on `main` named 2 stale cells (drift fingerprint `aa6cc1a25aef`):
`cuda/48/32` and `rocm/48/32` pinned DeepSeek-V4-Flash at a 77 GB smallest GGUF while the live
trending build reports 57 GB. This is the trend-drift route defined by the #2901/#3057 lane:
re-render rather than override.

## Key decisions

- Re-rendered through the fixed AGENTS.md order: `sync-registry` → `sync-quant-catalog` →
  `render-trend-list-matrix` → `render-engine-skill-gap` → `skills-validate` (18 skills, 18
  engines, 0 errors).
- The re-render rewrote `tests/fixtures/trend-list-matrix.json` (81 cases) plus the Hub answers
  it read into `tests/fixtures/hub-snapshot.json`, so the hermetic check and the live read agree
  on one commit.
- OpenSpec change: `trend-repin-deepseek-v4-flash` (validate passes).

## Current status

At the head: `make -s check-trend-list-fresh` exits 0 ("fresh: the fixture agrees with the live
trending in all 81 cells, fingerprint 8b5bb053568fd9f1, registry 2026-11-27T21:39:02Z") and
`make -s check-trend-list-matrix` exits 0. The `ci-hf-live` staleness step on `main` goes green
once this lands.
