# The wiki entry point is a topic map with bounded slices

**Date:** 2026-12-07 · **Issue:** #6376 · **OpenSpec change:** `wiki-index-budget`

## What was verified against the spec

`agent-wiki/index.md` used to be the flat list of every note: 1,318 lines and 211,992 bytes at
`origin/main` `2ef29b02c`, against 1,257 active records. Karpathy's own guidance is that an index
stops working past a couple of hundred pages, so the entry point was past the point where a lane
could use it.

The renderer (`scripts/wiki_index.py`) now writes two kinds of artifact:

- **the map** — `agent-wiki/index.md`, one line per topic: the topic, its page count, and the slice
  that holds its pages. Budget: `MAP_MAX_LINES = 80`, `MAP_MAX_BYTES = 10_000`. Measured on this
  tree: 23 lines, 2,043 bytes.
- **the slices** — `agent-wiki/_meta/<topic-slug>.md`, one per topic, plus `entities.md` and
  `archived.md`. Budget: `SLICE_MAX_PAGES = 250` pages, `SLICE_MAX_BYTES = 45_000`. A topic that
  overflows is split by year, then by month, then by ISO week — the split is derived from the page
  dates, never hand-arranged. 1,270 pages now sit in 24 slices; the only topic that splits is
  *Issues, PRs and review* (488 pages, 5 slices).

`make check-wiki-index` reddens a stale or missing map or slice, a stray file under `_meta/`, a
slice over its page or byte cap, a map over its line or byte cap, and a page no slice names.
`make wiki-index-report` prints the census the gate judges, with headroom.

## Key decisions

- **The map stays the entry point, the slices carry the lists.** The gate's completeness check now
  reads the links in the *committed* artifacts, so a note written after the last render is a finding
  rather than invisible.
- **Slices are vault pages, not metadata.** `scripts/wiki_graph.py` reads `agent-wiki/_meta/` like
  `entities/` and `_archive/`. Without that, removing the flat list from the index would have
  orphaned 1,165 notes and the shrink-only orphan ratchet (issue #6186) would have gone red. With
  it, the graph measures 1,297 nodes / 1,484 edges and 2 orphans, at the recorded baseline.
- **The contract does not apply to generated slices.** `scripts/wiki_schema.py` skips derived
  directories, so `_meta/` is not judged as a work record (issue #6193).
- **Budgets are named constants in the renderer**, so a change to a limit is a change to the gate in
  the same file, not a hidden number in prose.

## Status

`make -s wiki-index-build`, `check-wiki-index`, `check-wiki-schema`, `check-wiki-graph`, `lint`,
`check-docs` and `check-wiring` are green on this tree; `tests/test_wiki_index.py` runs 18 cases
including a fixture where a topic of 360 pages splits and a hand-written slice over the cap reddens
the gate.
