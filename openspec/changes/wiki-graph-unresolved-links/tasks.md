# Tasks: wiki-graph-unresolved-links (issue #6344)

- [x] Resolve every `[[wikilink]]` and markdown link in a note against the whole repo tree, recording non-note file targets as references
- [x] Redden `make check-wiki-graph` on a target that exists nowhere, and print it in `make wiki-graph-report`
- [x] Fix the two links the widened gate caught: the fleet-map contract link and the self-referential CHANGES row in the 2026-11-07 note
- [x] Write the rule in `agent-wiki/SCHEMA.md`
- [x] Keep the committed artifact stem-only so the retired-name gate stays green on a regenerated graph
- [x] Read the page-type and status vocabulary from `scripts/wiki_schema.py` so the schema gate and the graph gate agree (issue #6358)
- [x] Prove it: `pytest tests/test_wiki_graph.py rc=0`, `make check-wiki-graph rc=0`, `make openspec-validate NAME=wiki-graph-unresolved-links rc=0`
