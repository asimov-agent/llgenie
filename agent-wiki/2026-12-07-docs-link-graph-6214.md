---
type: tooling
status: reviewed
last-reviewed: 2026-12-07
date: 2026-12-07
issue: 6214
related: ["[[2026-12-06-wiki-graph-nodes-and-gate]]", "[[2026-12-06-wiki-index-render]]", "[[2026-12-06-wiki-schema-contract-6193]]"]
---

# The docs/ link graph is a gate now (issue #6214)

## What was verified against the spec

- `scripts/doc_graph.py` is the reader. A **document** is every `docs/**/*.md` except
  `docs/changes.d/` (those are one-row index fragments rendered into `CHANGES.md` by
  `make changes-index`); a **link** is a markdown `[text](target)`; `http(s)`, `mailto` and
  `ftp` targets are not edges; a relative target resolves against the repository root first and
  the document's own directory second.
- `make docs-links-report` prints the graph and exits 0; `make check-docs-links` fails RED on
  either finding class: a document `docs/ARCHITECTURE.md` cannot reach, or a link (including a
  `#heading` anchor checked against the headings of the file it names) that resolves to nothing.
- Baseline measured on `origin/main` `2ef29b02c`: 12 documents, **10 unreachable** from the map,
  and every reference page but `docs/FLEET-SOP.md` linked only by prose. Nine of the stale anchors
  in `docs/BOTS.md` were invisible because the heading regex matched only the first line of a file.
- After the change the graph is closed: 12 documents, 0 broken links, 0 unreachable, every page
  carrying at least one inbound link from the map or from a page the map reaches.
- `tests/test_doc_graph.py` covers both finding classes, the two path spellings, the anchor rule,
  the `changes.d` exclusion, and that the report never blocks.
- The gate is in `make ci-unit` immediately after `make check-docs` and is classified as a
  deferred (not fast) gate in `scripts/issue_bot_gates.py`.

## Current status

`make check-docs-links` rc=0 on this lane's tree. `docs/ARCHITECTURE.md` is the root: its
`## Repository layout` row now links each reference document instead of naming it in backticks,
and each reference page back-links to the map. Nothing in the corpus predates the convention, so
this gate is a hard rule rather than a ratchet — unlike the wiki link floor (issue #6196), which
records a debt it cannot yet clear.
