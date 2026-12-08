# 2026-12-07 — orientation is a gate, not a habit (#6364, #6370)

## What was verified against the spec

`openspec/changes/wiki-skill-before-pr/specs/wiki-orientation/spec.md` requires that the three reads
Karpathy's protocol asks of an agent — the schema, the index, the log tail — be producible from the
corpus by one command. Measured on this tree at the branch head:

- `make wiki-orient` runs in 0.33 s and prints the contract, the census, the graph, the topic map, the
  five most recent records and the last five `agent-wiki/log.md` entries.
- `make wiki-context CHANGED=<paths>` returns BM25 hits, one hop of the note graph off them, fused
  with reciprocal rank fusion; on the real corpus the change `scripts/wiki_graph.py mk/gates.mk`
  retrieves 7 pages, led by [[2026-12-07-wiki-graph-stem-only-6344]] and
  [[2026-12-06-wiki-graph-nodes-and-gate]].
- `make check-wiki-orient` exits 0 on a consistent corpus and 1 when `data/wiki-graph.json` is absent
  or behind the page count. It is a `ci-unit` roster step, so CI proves it too.
- `make lane-preflight` prints the orientation before the FAST gates, so a lane cannot open a PR
  without having read the corpus.
- The agent leg is `make wiki-maintain-agent`, and the lane is `.github/workflows/wiki-maintain.yml`,
  dispatch-only and rostered in `scripts/check_ci_discipline.py`'s `AGENT_LANES`.

## Key decision

Retrieval reuses the graph the corpus already builds (`scripts/wiki_graph.py`) instead of a new graph
layer, so the gate, the search and Obsidian's graph view agree on one topology (issue #6344). The
index/log/schema edges are filtered out of the traversal on purpose: they are navigation, not
knowledge, and counting them is what makes 1,231 islands look like one connected component
(issue #6343).

Orientation runs inside `lane_preflight` as a module call, not `make wiki-orient`, because GNU make
collapses every recipe failure to exit code 2 — the same reason the memory step is called directly.

## Current status

Implemented in `scripts/wiki_orient.py`, `mk/gates.mk` and `mk/bots.mk`, tested by
`tests/test_wiki_orient.py` (14 cases against a fixture corpus, never a mock), and gated by
`make check-wiki-orient` plus `make check-agent-skills`. The rest of the program — typed edges
(#6365), entity hubs (#6366), semantic orphans (#6367), hybrid vectors (#6368), the claim lifecycle
(#6373), contradiction detection (#6374) and the self-healing lint (#6375) — is tracked as the
sub-issues of the parent [[2026-12-06-wiki-schema-contract-6193]] lineage, #6364.
