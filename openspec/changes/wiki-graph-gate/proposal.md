## Why

`agent-wiki/` is the repo's memory: one dated note per landed change, indexed by
`CHANGES.md`. Measured on `main` at `e8e194fd3d2973e1612d25638665da131f361df7`: **1223 notes,
0 `[[wikilinks]]`, 0 connected components, 1223 orphan notes** (the tree's only `[[...]]` match
is the POSIX bracket class `[[:space:]]` inside a shell snippet). What `make check-docs` proves
is that a note references an issue and has an index row - it proves nothing about whether the
note connects to anything. A reader who wants to know which decision led to which has to grep
issue numbers; an agent that wants the neighbourhood of a change has no graph to walk.

The best-practice shape for an agent-maintained knowledge base is exactly this: a node per
Markdown page, edges as explicit `[[wikilinks]]`, YAML frontmatter that makes the nodes
queryable, and a lint that keeps the graph honest. The repo has the pages, the index and the
git history; it is missing the edges, the schema and the gate.

## What Changes

- `scripts/wiki_graph.py` builds the graph from `agent-wiki/`: a node per note, an edge per
  `[[wikilink]]` in the body or `related:` entry in the frontmatter, resolution by stem or H1
  title.
- Three make targets: `make wiki-graph-report` (the census), `make wiki-graph` (write
  `data/wiki-graph.json` + `data/wiki-graph-baseline.json`), `make check-wiki-graph` (the gate).
- `make check-wiki-graph` joins `make ci-unit` after `make check-docs`, and fails on: a
  `[[link]]` that resolves to no note, a self-link, frontmatter outside the schema (unknown key,
  unknown `type`, unknown `status`, a `last-reviewed` that is not `YYYY-MM-DD`), a committed
  `data/wiki-graph.json` that no longer matches the tree, an orphan count above the recorded
  baseline, or an edge count below it.
- The corpus predates the convention, so the connectivity rule is a **shrink-only ratchet** (the
  same shape as the import-root ratchet in `scripts/check_python.py`, issue #1101), not a hard
  requirement: no new islands, no lost edges, and every landed change moves the number down.
- The change seeds the graph: the note for this change links to four existing notes and those
  four link back.

## Out of scope (filed separately)

- The `llgenie-wiki-maintainer` profile - its `SOUL.md`, skills, host sync and the weekly lane
  that maintains frontmatter, the index and the log: issue #6188.
