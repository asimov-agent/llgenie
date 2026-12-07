## Why

`make check-wiki-graph` counts only note-to-note `[[wikilink]]` edges. Obsidian, reading the same `agent-wiki/` vault, reports three unresolved links that the gate never sees: `.github/workflows/registry-sync.yml`, `.github/workflows/stale-branch-cleanup.yml` and `agent-wiki/2026-11-07-ci-check-pr-base-stale-clean-attribution` (issue #6344). The disagreement between 0 and 3 is why neither number is trusted: the gate's definition of "link" is narrower than the reader's.

Running the widened resolver against the committed tree immediately surfaced two real defects the narrow gate had hidden: `agent-wiki/2026-12-06-fleet-map-gate.md` links to `2026-12-06-wiki-schema-contract.md`, a page that does not exist (the real page is `2026-12-06-wiki-schema-contract-6193.md`), and `agent-wiki/2026-11-07-ci-check-pr-base-stale-clean-attribution.md` is a stray CHANGES.md row whose only content is a link to itself.

## What Changes

- A link inside a note is any `[[target]]` **or** `[text](target)`; off-site URLs are not part of the graph.
- The target is resolved against the whole repo tree: a note is an edge, any other existing file is a recorded file reference, a target that exists nowhere is a finding that reddens the gate.
- A target written vault-relatively (`agent-wiki/<note>.md` inside the `agent-wiki/` vault) resolves to that note.
- `make wiki-graph-report` prints the unresolved set and the file references it accepted; `make check-wiki-graph` exits 1 on an unresolved link.
- The two links the widened gate caught are fixed in the corpus, and the rule is written in `agent-wiki/SCHEMA.md`.
- The graph gate's `type`/`status` vocabulary comes from `scripts/wiki_schema.py` (the contract's reader) instead of its own literals, and a declared type that contradicts the page's path is a finding (issue #6358).

## Impact

- Affected specs: `wiki-graph` (new requirement `link-resolution-against-the-tree`).
- Affected files: `scripts/wiki_graph.py`, `scripts/wiki_schema.py`, `tests/test_wiki_graph.py`, `agent-wiki/SCHEMA.md`, `agent-wiki/2026-12-06-fleet-map-gate.md`, `agent-wiki/2026-11-07-ci-check-pr-base-stale-clean-attribution.md`, `data/wiki-graph.json`, `data/wiki-graph-baseline.json`.
