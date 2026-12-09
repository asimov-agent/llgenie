## Why

Issue #6376: `agent-wiki/index.md` is 1,318 lines and 211,992 bytes at `origin/main`
(`2ef29b02c72c2a3982cc3dc4c0b8a850cacd3d8c`), and `make check-wiki-index` only proves it matches the
corpus — it says nothing about whether a lane can actually read it. Karpathy's own guidance is that a
single index page stops working around a couple of hundred pages; this corpus has 1,257 active records,
six times past that threshold, and it grows with every landed lane.

## What Changes

- `agent-wiki/index.md` becomes a **topic map**: one line per topic with its page count and the slice
  that holds that topic's pages, plus the entity and archive slices. It no longer carries the flat
  page list.
- The flat list moves to **derived slices** under `agent-wiki/_meta/<topic-slug>.md`, written only by
  `make wiki-index-build` (never hand-written), one slice per topic plus entities and archived records.
- Two declared budgets become gates in `make check-wiki-index`: the map under `MAP_MAX_LINES = 80`
  lines / `MAP_MAX_BYTES = 10_000` bytes, every slice under `SLICE_MAX_LINES = 700` lines /
  `SLICE_MAX_BYTES = 60_000` bytes. A breach is a RED finding naming the file and the number.
- `make wiki-index-report` prints the census the gate judges: map size, slice sizes, pages per topic
  and the headroom left against each budget.
- `scripts/wiki_schema.py` treats `agent-wiki/_meta/` as a derived artifact directory, so the slice
  files are not judged as work records by the page-contract gate.

## Impact

- Affected code: `scripts/wiki_index.py`, `scripts/wiki_schema.py`, `mk/gates.mk` (target text only),
  `agent-wiki/SCHEMA.md`, `agent-wiki/index.md`, new `agent-wiki/_meta/` files.
- No new make targets: `wiki-index-build`, `wiki-index-report` and `check-wiki-index` already exist and
  are already wired into `scripts/ci_unit.py` and the preflight.
