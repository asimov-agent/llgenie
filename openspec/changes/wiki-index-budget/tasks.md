## 1. The renderer

- [x] `scripts/wiki_index.py` renders `agent-wiki/index.md` as a topic map (one line per topic: count + slice link) instead of a flat list
- [x] The page lists are derived into `agent-wiki/_meta/<topic-slug>.md`, split by year, then month, then ISO week when a topic exceeds `SLICE_MAX_PAGES`
- [x] The declared budgets (`MAP_MAX_LINES`, `MAP_MAX_BYTES`, `SLICE_MAX_PAGES`, `SLICE_MAX_BYTES`) are named constants the gate reads

## 2. The gate

- [x] `make check-wiki-index` reddens a stale map, a stale or missing slice, a stray file under `_meta/`, a slice over its page/byte cap, a map over its line/byte cap, and a page no slice names
- [x] `make wiki-index-report` prints the census (map size, per-slice pages/bytes, headroom) and exits 0
- [x] `scripts/wiki_schema.py` treats `agent-wiki/_meta/` as derived artifacts, not records
- [x] `scripts/wiki_graph.py` reads the slices as vault pages so the topic map's structure keeps the notes connected

## 3. Tests and docs

- [x] `tests/test_wiki_index.py` covers the map, the split, the budget breach, the stray slice, and the committed corpus
- [x] `agent-wiki/SCHEMA.md` names the slice page type and the budgets
- [x] `docs/BOTS.md` describes the three wiki-index targets as they now behave

## 4. Proofs before pushing

- [x] `make -s wiki-index-build` + `make -s check-wiki-index` green on the tree
- [x] `make -s check-wiki-schema` and `make -s check-wiki-graph` green after re-render
- [x] the wiki test modules pass, and `make lint` + `make check-docs` + `make check-wiring` are green
