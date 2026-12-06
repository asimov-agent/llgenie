# Proposal: wiki-schema-contract

## Why

`agent-wiki/` is the fleet's memory and nothing decides what a page is allowed to look like.
Measured at `origin/main` `a5cf9d606` with a read-only census of the corpus:

- 1,224 notes, 3,016,248 bytes, median 2,292 chars;
- 2 pages carry YAML frontmatter, 1 page carries a `[[wikilink]]`, 14 pages have no H1 title, and 1
  note cites no issue or PR at all;
- every note has its `docs/changes.d/` fragment (`make changes-index-report`: 1,224 fragments, 1,224
  rows, 0 defects) — the index is complete, the page shape is not;
- 11 stems repeat across 27 notes and 15 further note pairs share a 5-shingle Jaccard of
  0.65 or more — a corpus that re-describes the same change instead of folding it into one page.

`make check-docs` (`scripts/check_docs.py`) enforces only two things: a note must name an issue or
PR, and every note must have an index fragment. So the wiki has no page type, no ownership, no
link structure and no archive rule: a superseded decision and a fresh landing record are the same
kind of file, and the corpus grows by accretion instead of by compilation. GitHub issue: #6193.

## What Changes

- `agent-wiki/SCHEMA.md` becomes the contract: record pages (`YYYY-MM-DD-<stem>.md`), entity pages
  (`agent-wiki/entities/<name>.md`), archive pages (`agent-wiki/_archive/<stem>.md`), the required
  shape of each, and the rule that `index.md` / `log.md` are rendered artifacts, never hand-edited.
- `scripts/wiki_schema.py` reads the corpus and the fragments and reports findings per rule. It is
  the only reader of the contract; no other script re-derives it.
- `data/wiki-schema-baseline.json` grandfathers the debt that exists at landing. `make
  check-wiki-schema` fails RED only on a finding the baseline does not already record, so the
  existing 1,224 pages do not have to be rewritten in this change and the debt can only shrink.
- Makefile entry points, owned by the profile that runs them (documentation-maintainer):
  `make wiki-schema-report` (prints the census, exits 0), `make check-wiki-schema` (fails RED on a
  new violation), `make wiki-schema-baseline` (re-records the grandfathered set), and
  `make wiki-maintain` (the stage runner: schema, index coherence, link density, duplicate stems,
  archive, staleness — one line per stage, exits non-zero when a gated stage is red).
- `make check-wiki-schema` joins the `ci-unit` sequence after `make check-docs` and is classified in
  `scripts/issue_bot_gates.py` as a deferred gate (its verdict moves only when the wiki or the
  schema changes, not on every bot push).
- `tests/test_wiki_schema.py` proves the contract on a fixture corpus: a compliant page passes, a
  page without a title is named, a grandfathered page passes, an entity page with one wikilink is
  named, an archive page without `status: superseded` is named, a note with no fragment is named,
  and the baseline rewrite only removes findings (it never grows the debt).

## Not covered

Each item is its own linked issue, tracked under the umbrella #6192: the rendered `index.md` and
`log.md` (https://github.com/asimov-agent/llgenie/issues/6194), entity/concept pages for engines,
engines and gates (https://github.com/asimov-agent/llgenie/issues/6195), link density and the
orphan gate (https://github.com/asimov-agent/llgenie/issues/6196), the merge of the 26 duplicate
notes (https://github.com/asimov-agent/llgenie/issues/6197), the `_archive/` move and its consumers
(https://github.com/asimov-agent/llgenie/issues/6198), and the staleness/contradiction lint
(https://github.com/asimov-agent/llgenie/issues/6199).
