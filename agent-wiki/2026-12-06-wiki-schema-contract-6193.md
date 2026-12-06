# 2026-12-06 — the agent-wiki page contract, gated by `make check-wiki-schema`

Issue #6193 (umbrella #6192). The wiki is the fleet's memory, but nothing said what a page is
allowed to look like. This change writes the contract in `agent-wiki/SCHEMA.md` and makes it a gate.

## What was measured

At `origin/main` `a5cf9d606`, read-only census of `agent-wiki/`: 1,224 pages, all records, 0 entity
pages, 0 archive pages. 14 pages open with prose instead of an H1, 1 cites no issue or PR, 1 carries
a `[[wikilink]]`, 2 carry frontmatter. Every note has its `docs/changes.d/` fragment
(`make changes-index-report`: 1,224 fragments, 1,224 rows, 0 defects). 11 stems repeat across 27
notes.

## Decisions

- Three page types: record (`YYYY-MM-DD-<stem>.md`), entity (`entities/<name>.md`), archive
  (`_archive/<stem>.md`). A superseded record is moved, never deleted.
- The debt that predates the contract is grandfathered in `data/wiki-schema-baseline.json` — 15
  findings (14 `no-title`, 1 `no-ref`) — so 1,224 notes need not be rewritten at once and a page
  added after landing has to comply the day it is added. `make wiki-schema-baseline` re-records the
  set, which can only shrink.
- Maintenance runs through Makefile targets owned by the documentation-maintainer lane:
  `make wiki-schema-report` (prints, exits 0), `make check-wiki-schema` (fails RED on a new
  violation), `make wiki-schema-baseline`, `make wiki-maintain` (schema → index → links → dedupe →
  archive → staleness, one verdict line each, fails closed). `check-wiki-schema` joins the
  `ci-unit` sequence after `check-docs` and is classified DEFERRED in
  `scripts/issue_bot_gates.py`.
- Only the schema stage is gated in this lane; index coherence, link density, duplicate stems,
  archive and staleness report their numbers and stay open as
  https://github.com/asimov-agent/llgenie/issues/6194,
  https://github.com/asimov-agent/llgenie/issues/6195,
  https://github.com/asimov-agent/llgenie/issues/6196,
  https://github.com/asimov-agent/llgenie/issues/6197,
  https://github.com/asimov-agent/llgenie/issues/6198 and
  https://github.com/asimov-agent/llgenie/issues/6199.

## Status

`make check-wiki-schema` is green at this head with 15 grandfathered and 0 new findings; the gate is
proven non-vacuous by `tests/test_wiki_schema.py`, which reddens on a page added after the baseline
and proves the baseline ratchet only shrinks.
