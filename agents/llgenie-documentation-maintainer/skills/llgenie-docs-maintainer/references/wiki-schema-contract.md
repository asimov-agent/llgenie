# The wiki page contract, and the Makefile lane that maintains it (issue #6193)

`agent-wiki/SCHEMA.md` is the contract; `scripts/wiki_schema.py` is the only reader of it. Nothing in
the lane is hand-run: every action has a target.

## The four targets

| target | what it does | exit |
|---|---|---|
| `make wiki-schema-report` | census: pages by type, findings per rule, grandfathered debt | 0, always |
| `make check-wiki-schema` | names every finding not in `data/wiki-schema-baseline.json` | 1 on a new violation |
| `make wiki-schema-baseline` | re-records the grandfathered set from the current census | 0 |
| `make wiki-maintain` | schema → index coherence → link density → duplicate stems → archive → staleness, one verdict line per stage | 1 when a gated stage is red |
| `make error-ledger-report` | prints `data/error-ledger.json`: every recurring mistake, its gate, its cause, its guard | 0, always (issue #6551) |
| `make check-error-ledger` | fails on a row missing a field, an unknown status, a guard that is not a make target, an open row past the 14-day grace window, or a row the entity page omits | 1 on a finding (issue #6551) |

## The rules the gate enforces

- **record** — `agent-wiki/YYYY-MM-DD-<stem>.md`: H1 title, at least one `#<number>` reference, and a
  fragment of the same name in `docs/changes.d/`.
- **entity** — `agent-wiki/entities/<name>.md`: at least two `[[wikilinks]]` and a `## Sources`
  section naming the records it was compiled from.
- **archive** — `agent-wiki/_archive/<stem>.md`: a superseded record, carrying `status: superseded`.
  A record is moved, never deleted.
- `index.md` and `log.md` are rendered artifacts: written by targets, never hand-edited.

## The ratchet

The corpus that predates the contract is grandfathered in `data/wiki-schema-baseline.json` — at
landing, 15 findings (14 pages with no title, 1 with no issue reference) out of 1,224 pages. The
gate reddens a page **added** after the contract, never the legacy set, so the recorded debt can only
fall. Re-run `make wiki-schema-baseline` only when a legacy page is genuinely fixed; never add a new
page to the baseline to make a red run green.

## Why the gate is not vacuous

`tests/test_wiki_schema.py` proves both directions on a fixture corpus: a compliant page passes; a
page with no title, a thin entity page, an archive page without a status, and a record with no
fragment are each named; a grandfathered page does not redden the check and the same page added
after the baseline does; the baseline rewrite never grows.
