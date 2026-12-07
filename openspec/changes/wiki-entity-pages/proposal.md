# Proposal: compile one wiki entity page per fleet lane

## Why

`agent-wiki/` holds 1,225 dated records and no concept layer (issue #6215, measured at
`origin/main` `3b23f6c7c3334910bf03d27effa680fb81e8d210`). "Who owns the wiki", "who owns CI gates",
"what does the reviewer actually do" have no page — they are scattered across notes. The roster in
`docs/ARCHITECTURE.md` names 13 lanes in prose, and `.github/workflows/` names a profile in only 3 of
39 workflows, so lane ownership is folklore rather than an artifact.

Karpathy's wiki pattern is records plus a compiled concept layer: the record is the append-only
evidence, the entity page is the compiled answer, and the page cites the records it was compiled
from. That is what this change adds for the fleet lanes.

## What Changes

- `scripts/wiki_entities.py` renders one entity page per manifest profile into
  `agent-wiki/entities/<profile>.md`: what the lane is, the standing rules it carries, the make
  targets it names, the lanes it hands off to, and the corpus notes that mention it.
- `make wiki-entity-build` writes them; `make wiki-entity-report` prints the census and exits 0;
  `make check-wiki-entities` fails RED when a manifest lane has no page, a page does not match the
  render, a page has no `## Sources` section with resolvable notes, or a `[[wikilink]]` points at a
  lane that does not exist.
- `docs/ARCHITECTURE.md`'s fleet roster links every lane row to its entity page, so the reference
  document points at the compiled answer instead of describing it in prose.
- The entity-page behaviour lands in the owning profile's `SOUL.md` (issue #6235): the live
  documentation-maintainer profile carried 780 b of behaviour the tree lacked, so sync refused on
  every branch. The tree now carries it and `sync-agent-profile ... CHECK=1` reports a byte-for-byte
  match.

## Out of Scope

- Entity pages for engines, gates and CI lanes (issue https://github.com/asimov-agent/llgenie/issues/6195)
  extend the same gate later; this change ships the lane layer only.
- The graph edges those pages create (issue https://github.com/asimov-agent/llgenie/issues/6186).
