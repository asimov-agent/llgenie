# Wiki entity pages for the fleet lanes (issue #6215)

Verified against `openspec/changes/wiki-entity-pages/` on 2026-12-06.

**What was verified.** `scripts/wiki_entities.py` renders one page per lane in `agents/manifest.json`
into `agent-wiki/entities/<lane>.md`. Measured at the branch head: 13 lanes, 13 pages,
`make check-wiki-entities` rc 0 ("13 lane page(s) match the tree") and
`make check-fleet-entity-pages` rc 0. `docs/ARCHITECTURE.md`'s fleet roster now links every lane to
its page. `tests/test_wiki_entities.py` proves the four failure modes hermetically: a lane with no
page, a hand-edited page, a wikilink to a lane that does not exist, and a page with fewer than two
sources or a source that points at a deleted note.

**Decisions.**
- The page is generated from the tree, not written by hand, so it cannot drift from the manifest or
  from a lane's own instruction files; the check byte-compares committed pages against the render.
- Entry points are filtered to targets the Makefile actually defines, so an entity page can never
  advertise a command that does not exist.
- Entity pages live under `agent-wiki/entities/`, which the changes-index glob does not read, so they
  do not need `docs/changes.d/` fragments; the dated record of this change is this note.
- The graph edges the wikilinks create are the next lane (issue
  https://github.com/asimov-agent/llgenie/issues/6186); entity pages for engines and gates are a
  separate issue (https://github.com/asimov-agent/llgenie/issues/6195).

**Status:** implemented in worktree `llgenie-wt/wiki-entity-pages` on `feat/wiki-entity-pages`; the
PR is opened against `main` with the acceptance criteria ticked and proven at the head sha.
