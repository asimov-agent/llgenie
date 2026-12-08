---
type: tooling
status: reviewed
last-reviewed: 2026-12-07
date: 2026-12-07
issue: 6196
related: ["[[2026-12-06-wiki-graph-nodes-and-gate]]", "[[2026-12-06-wiki-schema-contract-6193]]", "[[2026-12-06-wiki-index-render]]", "[[2026-11-20-orphan-commit-guard-442]]"]
---

# 2026-12-07 — the graph gate now measures how connected a page is (issue #6196)

## What was verified against the spec

- **The measurement that framed it.** At `origin/main` `2ef29b02c72c2a3982cc3dc4c0b8a850cacd3d8c`,
  `make -s check-wiki-graph` reports `1273 nodes, 1463 edges, 2 orphan(s)`: the graph is one
  connected component, but 1,255 of its 1,273 pages carry fewer than two links onward. Connectivity
  was the win of issue #6186; density is the next gate.
- **ADDED**: `MIN_OUTBOUND_LINKS = 2` in `scripts/wiki_graph.py`, a `density()` that returns every
  page below the floor with its outbound count, and the `links-report` verb wired to
  `make wiki-links-report` — the census prints the floor, the pages below it, the orphan count
  against the baseline, and always exits 0.
- **ADDED**: a shrink-only `sparse_pages` ratchet in `findings()`. A page written with fewer than
  two outbound links raises the count and reddens `make check-wiki-graph`, naming the page; a page
  linked up lowers the count and the recorded number follows.
- **MODIFIED**: `make wiki-graph` writes `sparse_pages` and `link_floor` into
  `data/wiki-graph-baseline.json` and appends the census to `agent-wiki/log.md` through
  `scripts/wiki_index.py`'s append path. The log is only appended to when it already exists, since
  `log.md` is itself a node: seeding it mid-write would make the artifacts written by the same run
  stale against the tree the gate reads.
- **Tests**: `tests/test_wiki_graph.py` gained the census, the red on a page below the floor, the
  fall when a page is linked up, and the report's rc-0 contract. `make -s check-wiki-graph` exits 0
  on the real corpus; `pytest tests/test_wiki_graph.py -q` is 28 passed.

## Key decisions

- The floor lives in the graph gate, not `check-wiki-schema`: a link is a graph property, and the
  graph already holds the ratchet baseline (issue #6186). The issue's acceptance wording was
  retitled to match.
- A floor of 2 mirrors the entity-page contract (issue #6215), which already demands two wikilinks
  per lane page, so the two gates agree on what a connected page looks like.
- Grandfathering was not needed: the ratchet records the debt at the commit that measures it, so the
  legacy 1,255 pages are tolerated as a number that may only fall.

## Current status

Landed on the branch behind the PR for issue #6196; the board wiki is 1,274 nodes, 1,468 edges,
2 orphans, and the recorded sparse count is 1,255.
