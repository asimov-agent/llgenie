## Why

`docs/` is a reference set with no enforced connectivity. Measured 2026-12-07 on `origin/main`
`2ef29b02c72c2a3982cc3dc4c0b8a850cacd3d8c` (read-only census of the tree): `docs/` holds 11
top-level markdown documents plus `docs/CI/run-failure-reactor-verify-1498.md`, and the link graph
over them has **9 documents unreachable from `docs/ARCHITECTURE.md`** — `BOT-FLEET.md`, `BOTS.md`,
`ENGINES.md`, `RENOVATE.md`, `SCANNERS.md`, `SCANS.md`, `SECURITY.md`, `TESTING.md`, `VISION.md`.
The architecture map names those files in backticks in its `## Repository layout` row (line 191),
so a reader can see the names but cannot click them. `docs/BOT-FLEET.md` — the page that answers how
the bots work together — is linked by exactly one other doc (`docs/BOTS.md`).
`scripts/check_docs.py` checks README links and change-note references, never the reference docs'
own graph, so an orphan doc is invisible to every gate.

## What Changes

- ADD `scripts/doc_graph.py`: build the adjacency of the documents under `docs/` from markdown
  links, rooted at `docs/ARCHITECTURE.md`.
- ADD `make docs-links-report`: print every document, its inbound and outbound links, and the
  documents unreachable from the root. A report prints and never blocks a merge (exit 0).
- ADD `make check-docs-links`: fail RED when a document under `docs/` is unreachable from
  `docs/ARCHITECTURE.md`, or when a markdown link inside a document resolves to a file the
  repository does not have.
- MAKE THE GRAPH REAL: link every document from the architecture map, and give every document a
  back-link to it, so the map is complete and no doc is reachable only by accident.
- WIRE both targets into the `ci-unit` roster and classify the gate for the fast-gate roster.

## Impact

- Affected capabilities: the documentation gates, the fleet docs' make-target census.
- Affected code: `scripts/doc_graph.py` (new), `mk/gates.mk`, `scripts/ci_unit.py`,
  `scripts/issue_bot_gates.py`, `docs/ARCHITECTURE.md`, `docs/BOT-FLEET.md`, `docs/BOTS.md`,
  `docs/ENGINES.md`, `docs/RENOVATE.md`, `docs/SCANS.md`, `docs/SCANNERS.md`, `docs/SECURITY.md`,
  `docs/TESTING.md`, `docs/VISION.md`, `docs/FLEET-SOP.md`, `tests/test_doc_graph.py`,
  `tests/test_ci_unit_stage.py`, `agent-wiki/`.
- No new dependency, no engine touched, no schema change.
