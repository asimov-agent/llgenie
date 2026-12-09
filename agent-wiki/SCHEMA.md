# agent-wiki schema

The wiki is a compiled corpus, not a log: a landing record is read once and then folded into the
pages that describe the thing the change touched. This file is the contract; `scripts/wiki_schema.py`
is the only reader of it, and `make check-wiki-schema` is the gate that keeps it true (issue #6193).

## Page types

| type | path | what it is |
|---|---|---|
| record | `agent-wiki/YYYY-MM-DD-<stem>.md` | a dated landing note: what was verified against the spec, the decision, the status |
| entity | `agent-wiki/entities/<name>.md` | a page about one thing that outlives a single change: an engine, a gate, a lane, a rule |
| archive | `agent-wiki/_archive/<stem>.md` | a superseded record. A record is never deleted; it is moved here with `status: superseded` |
| slice | `agent-wiki/_meta/<topic-slug>.md` | the page list a topic of the entry point links to; rendered by `make wiki-index-build`, never hand-written (issue #6376) |

`agent-wiki/index.md` and `agent-wiki/log.md` are rendered artifacts of the corpus. They are written
by targets, never by hand.

## The entry point and its budgets (issue #6376)

`agent-wiki/index.md` is a **topic map**: one line per topic with its page count and the slice that
holds that topic's pages. A topic with more than `SLICE_MAX_PAGES = 250` pages is split — by year,
then by month, then by ISO week — into slices under `agent-wiki/_meta/`, and the topic gets a
sub-map linking them. `make check-wiki-index` reddens a map over `MAP_MAX_LINES = 80` lines or
`MAP_MAX_BYTES = 10_000` bytes, a slice over 250 pages or `SLICE_MAX_BYTES = 45_000` bytes, a
missing or stale slice, a file under `_meta/` the build does not render, and a page no slice names.

## Shape of every page

1. an H1 title (`# <title>`) as the first line after any frontmatter;
2. at least one issue or PR reference (`#<number>`);
3. an entity page carries at least two `[[wikilinks]]` and a `## Sources` section naming the record
   stems it was compiled from;
4. an archive page carries a `status: superseded` line;
5. every record has exactly one fragment in `docs/changes.d/` — the index row for it.

## The gate

| target | behaviour |
|---|---|
| `make wiki-schema-report` | prints the census (pages by type, findings per rule, grandfathered debt), exits 0 |
| `make check-wiki-graph` | exits 1 naming the path and rule of any finding not recorded in `data/wiki-graph-baseline.json`; it reads the same `type`/`status` vocabulary as this file (issue #6358) |
| `make wiki-schema-baseline` | re-records the grandfathered set from the current census — the debt it stores can only shrink |
| `make wiki-maintain` | runs the stages in order (schema, index coherence, link density, duplicate stems, archive, staleness), one verdict line each, exits non-zero when a gated stage is red |

The debt that exists at landing is grandfathered in the baseline so 1,224 notes need not be
rewritten at once; a page added after the contract lands has to comply on the day it is added.

## Links

A link inside a note - `[[target]]` or `[text](target)` - is resolved against the **whole repo tree**,
not just the vault. A target that is a note becomes an edge between notes; a target that exists as any
other file (a workflow, a data json) is recorded as a file reference; a target that exists nowhere is a
finding. A link written as `agent-wiki/<note>.md` is the same note as `<note>`, because the vault Obsidian
opens is `agent-wiki/` while the gate reads the tree (issue #6344).

| target | behaviour |
|---|---|
| `make wiki-graph-report` | prints nodes, edges, orphans, components, the unresolved links and the file references, exits 0 |
| `make check-wiki-graph` | exits 1 naming any unresolved link, a self-link, a malformed frontmatter, a stale committed graph, or an orphan count above the recorded baseline |
