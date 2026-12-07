# 2026-12-07 — the committed graph mirrors stems, not dated titles (#6344, PR #6353)

## What was verified against the spec

`openspec/changes/wiki-graph-unresolved-links/specs/wiki-graph/spec.md` now carries the requirement
"The committed graph carries stems, not dated titles": `data/wiki-graph.json` records a connected note
as its stem plus its in/out edges, never the note's H1 prose. Verified on this tree at the branch head:
`make -s wiki-graph` writes 1241 nodes / 1250 edges / 2 orphans, `make -s check-wiki-graph` exits 0,
and `make -s check-module-names` exits 0 — the two gates that previously contradicted each other.

## Key decision

The graph artifact used to copy each note's title. `make check-module-names` exempts the dated corpus
(`agent-wiki/`, `openspec/changes/`) but reads every other live file, so a regenerated graph inherited a
retired CLI spelling from a dated note title and reddened the unit battery. Titles stay in the notes;
the artifact carries stems only. A generated mirror of dated history is not itself dated history, so it
must not carry prose the guard refuses.

## Current status

Implemented in `scripts/wiki_graph.py`, proven by `tests/test_wiki_graph.py`
(`test_the_committed_artifact_mirrors_stems_not_dated_titles`), validated by
`NAME=wiki-graph-unresolved-links make -s openspec-validate`, and landed through PR #6353 against
issue #6344.
