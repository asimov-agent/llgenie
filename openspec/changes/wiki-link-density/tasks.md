# Tasks: wiki-link-density

## Renderer

- [x] Add `MIN_OUTBOUND_LINKS` and a `density()` that returns every page below the floor with its outbound link count
- [x] Record `sparse_pages` (and the floor) in `data/wiki-graph-baseline.json` from `make wiki-graph`
- [x] Append the measured census to `agent-wiki/log.md` from `make wiki-graph` through the sanctioned log path

## Gate

- [x] `make wiki-links-report` prints the density census and exits 0 whatever the debt
- [x] `make check-wiki-graph` fails RED when the sparse count rises above the recorded baseline, naming the pages

## Tests, docs and wiring

- [x] `tests/test_wiki_graph.py` exercises the floor, the ratchet rise, the ratchet fall and the report
- [x] The new target is documented (`docs/BOTS.md` prose) and its Makefile help line names the gate
- [x] A dated `agent-wiki/` record and a `docs/changes.d/` fragment name issue #6196 and this PR
- [x] `make openspec-validate NAME=wiki-link-density`, `make check-wiki-graph`, `make check-wiki-index`, `make check-docs`, `make check-wiring` and `make lane-preflight` pass at the head
