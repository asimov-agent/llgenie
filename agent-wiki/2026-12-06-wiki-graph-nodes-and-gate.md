---
type: tooling
status: reviewed
last-reviewed: 2026-12-06
date: 2026-12-06
issue: 6186
related: ["[[2026-10-29-changes-index-per-change-file]]", "[[2026-11-20-orphan-commit-guard-442]]", "[[2026-11-05-docs-maintainer-change-note-locate-by-issue]]", "[[2026-10-13-weekly-registry-sync]]"]
---

# 2026-12-06 — the agent-wiki notes are a graph, and the graph has a gate (issue #6186)

## What was verified against the spec

- **The measurement that started it.** `make wiki-graph-report` at `origin/main`
  `e8e194fd3d2973e1612d25638665da131f361df7`: 1223 notes in `agent-wiki/`, **0 edges**,
  1223 orphan notes, 0 connected components, 2164 distinct issue references. `grep -rlE` for a
  double-bracket pattern across `agent-wiki` returned a single file, and its only hit was the
  POSIX bracket class inside a shell snippet. No note carries YAML frontmatter except the few
  written by the profile fleet (`title:`/`date:`/`issue:`). So the repo's memory is 1223
  disconnected dated logs: `make check-docs` proves each note has an issue reference and an index
  row, and nothing proves it connects to anything.
- **New tool** `scripts/wiki_graph.py` with three commands behind three make targets:
  `make wiki-graph-report` (the census), `make wiki-graph` (rebuild
  `data/wiki-graph.json` + `data/wiki-graph-baseline.json`), `make check-wiki-graph` (the gate).
  A node is a note, an edge is a wikilink in the body or a `related:` entry in the frontmatter;
  a link resolves by stem or by the note's H1 title, so a link naming a note's heading finds the
  file behind it.
- **What the gate fails on**, each proven by its own test in `tests/test_wiki_graph.py` (14
  tests, run by `make test-unit` through `scripts/ci_unit.py`, which now calls
  `make check-wiki-graph` after `make check-docs`):
  - a wikilink that resolves to no note (a claim with no referent);
  - a note that links to itself;
  - frontmatter outside the schema: an unknown key, a `type` outside
  `entity|concept|source|synthesis|decision|incident|tooling`, a `status` outside
  `draft|reviewed|stale`, a `last-reviewed` that is not `YYYY-MM-DD`;
  - a link written inside a code span or fenced block - that is an example, not an edge;
  - a committed `data/wiki-graph.json` that no longer matches the tree;
  - the **shrink-only ratchet**: the orphan count may not grow and the edge count may not
  shrink. The corpus predates the convention, so demanding connectivity of 1223 legacy notes
  would red on day one and be ignored; a ratchet makes every new island a finding while the
  legacy set is retired one edge at a time - the same shape as the import-root ratchet
  (`scripts/check_python.py`, issue #1101).
- **Seeded edges so the graph is not empty at landing**: this note links out to four existing
  notes, and those four link back: 2026-10-29-changes-index-per-change-file (the index mechanism
  this graph sits beside), 2026-11-20-orphan-commit-guard-442 (the ratchet precedent),
  2026-11-05-docs-maintainer-change-note-locate-by-issue (the docs gate this gate extends), and
  2026-10-13-weekly-registry-sync (the weekly-lane precedent).

## Decisions

- `agent-wiki/` is the vault. A second wiki tree would be a second source of truth, and the
  fleet already maintains this one; the change adds edges, schema and a gate to the tree that
  exists.
- The graph artifact is committed under `data/` (like `data/orphan-baseline.json`), so an agent
  can read the neighbourhood of a note without re-parsing 1223 files, and the gate can tell
  whether the artifact has rotted.
- No Obsidian dependency. The repo is git and Markdown already; the traversal the best-practice
  note recommends (search, then expand by backlinks, then read the neighbourhood) is implemented
  in-repo as `report` plus the committed adjacency list. An Obsidian vault can point at
  `agent-wiki/` directly - the double-bracket links are Obsidian-native.

## Current status

Landed in this change: the tool, the three targets, the gate wired into `ci-unit`, the committed
graph and baseline, 14 tests, and the seed edges. Growing the graph past the seed is the
`llgenie-wiki-maintainer` lane (SOUL.md + skills in `agents/`, synced to the host, maintaining
frontmatter, index and log on a weekly lane): https://github.com/asimov-agent/llgenie/issues/6187.
