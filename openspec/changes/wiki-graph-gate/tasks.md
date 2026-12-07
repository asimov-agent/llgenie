# Tasks: wiki-graph-gate

- [x] Measure the corpus as it stands: `agent-wiki/` holds 1223 dated notes, the only `[[…]]`
  match in the tree is a shell bracket class, and no note carries graph frontmatter — the graph
  has 0 edges and 1223 islands (`make wiki-graph-report` at `origin/main` `e8e194fd3`).
- [x] Implement `scripts/wiki_graph.py`: `report`, `check`, `write` over a node-per-note graph
  with `[[wikilink]]` and `related:` edges, resolution by stem or H1 title, code spans excluded,
  and a shrink-only orphan/edge ratchet in `data/wiki-graph-baseline.json`.
- [x] Wire the three make targets (`wiki-graph`, `wiki-graph-report`, `check-wiki-graph`) in
  `mk/gates.mk` with `##` help lines so `check-wiring` sees them.
- [x] Run `make check-wiki-graph` in the `make ci-unit` battery beside `make check-docs`.
- [x] Place `scripts/wiki_graph.py` in the `Structural gates` layer of
  `scripts/package-layers.json`.
- [x] Write `tests/test_wiki_graph.py` covering edges, orphan/orphan-ratchet, dangling links,
  self-links, title resolution, links inside code, frontmatter schema, stale artifact, and the
  real repo corpus.
- [x] Seed the first edges so the gate has something to hold: the dated note for this change plus
  back-links from the four notes it touches (changes-index, orphan-commit guard, docs-maintainer
  locate-by-issue, weekly registry sync).
- [x] Document the targets in `README.md` ("Documentation and its gates") and the graph artifacts
  in `docs/ARCHITECTURE.md`'s Data section.
- [x] Record the dated note `agent-wiki/2026-12-06-wiki-graph-nodes-and-gate.md` and its
  `docs/changes.d/` fragment.
- [x] Prove the change against the gates: `make lint`, `make check-wiring`,
  `make check-package-layers`, `make check-workflows`, `make check-docs`,
  `make check-wiki-graph`, `make openspec-validate NAME=wiki-graph-gate` — all exit 0 on this tree.
