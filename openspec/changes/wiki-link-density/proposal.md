# Change: raise the wiki link density with a measured ratchet

## Why

Issue #6196: the corpus is a graph in name only. `make check-wiki-graph` (issue #6186) already
ratchets the *orphan* count and rejects dangling links, but nothing measures how connected a page
actually is: a note with one outbound link and a note with twelve both pass, and a note added with
no links at all becomes a finding only if its total degree is zero. Measured at `origin/main`
`2ef29b02c72c2a3982cc3dc4c0b8a850cacd3d8c`, `make -s check-wiki-graph` reports `1274 node(s) 1467
edge(s), 2 orphan(s)` while `make -s wiki-graph-report` prints the same census with no per-page
density at all — there is no target that names the pages a reader cannot follow onward from.

## What Changes

- **ADDED**: `make wiki-links-report` prints the density census — every page whose outbound links
  fall below the floor, the dangling links, and the orphan count against the recorded baseline.
- **ADDED**: a shrink-only `sparse_pages` ratchet in `make check-wiki-graph`: the number of pages
  with fewer than `MIN_OUTBOUND_LINKS` (2) outbound note links may only fall, so a new link-less
  page is a finding the moment it is written (issue #6196, the same shape as the orphan ratchet and
  the import-root ratchet, issue #1101).
- **MODIFIED**: `make wiki-graph` records the density baseline in `data/wiki-graph-baseline.json`
  and appends the measured census to `agent-wiki/log.md` through the sanctioned log-append path, so
  the corpus memory carries the number each run (issue #6196 acceptance item 3).

## Out of scope

- Typing the edges (issue #6365), the semantic-orphan gate (issue #6367), and the self-healing lint
  (issue #6375) stay in their own issues.
