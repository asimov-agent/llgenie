## 1. The graph reader

- [x] `scripts/doc_graph.py`: build the adjacency of every markdown document under `docs/` (excluding `docs/changes.d/`), rooted at `docs/ARCHITECTURE.md`, resolving links root-relative and doc-relative
- [x] `make docs-links-report` prints the census (documents, inbound, outbound, unreachable) and exits 0
- [x] `make check-docs-links` fails RED on an unreachable document or a link that resolves to no file

## 2. Make the graph real

- [x] Link every reference document from `docs/ARCHITECTURE.md`'s layout row
- [x] Give every reference document a back-link to `docs/ARCHITECTURE.md`
- [x] Link the durable `docs/CI/run-failure-reactor-verify-1498.md` record from `docs/BOTS.md`
- [x] Refresh the fleet-measure stamp in the four fleet documents so the make-target census matches the tree

## 3. Wire it into the gates

- [x] Add both targets to `mk/gates.mk` with `##` help lines and `.PHONY`
- [x] Add `make check-docs-links` to the `ci_unit` roster and re-pin `tests/test_ci_unit_stage.py`'s count and order
- [x] Classify the new gate in `scripts/issue_bot_gates.py`
- [x] Document both targets so `make check-docs` is green

## 4. Tests and records

- [x] `tests/test_doc_graph.py`: the injected orphan case, the broken-link case, the report line, and the repository's own docs passing
- [x] `agent-wiki/` record plus its `docs/changes.d/` fragment
- [x] Prove the gate end to end: `make docs-links-report` rc=0, `make check-docs-links` rc=0, `make check-docs` rc=0, `make check-wiring` rc=0, `pytest tests/test_doc_graph.py -q` rc=0
