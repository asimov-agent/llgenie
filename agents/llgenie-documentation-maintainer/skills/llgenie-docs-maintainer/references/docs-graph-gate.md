# The docs/ reference graph (issue #6214)

The reference documents are one graph, not a pile of pages. Two targets, one contract:

| Target | What it does |
|---|---|
| `make docs-links-report` | walks the link graph rooted at `docs/ARCHITECTURE.md` and prints, per document: in-links, out-links, and any link whose target file or heading anchor does not resolve. Exits 0 whatever it finds. |
| `make check-docs-links` | exits 1 naming: a `docs/**/*.md` page no other document reaches from the map, or a markdown link — anchor included — that resolves to nothing. |

The reader is `scripts/doc_graph.py`. `docs/changes.d/` fragments are rows rendered into
`CHANGES.md`, not pages, so they are not nodes.

## Rules the lane follows

- **A new document is unreachable until it is linked.** Adding `docs/FOO.md` without a link from the
  map (or from another reachable page) is a finding on the same head. Link it in the commit that adds
  it.
- **An anchor is a link.** `docs/BOTS.md#entry-point-per-lane` is only valid if that heading exists;
  the slug is spelled the way GitHub spells it (lowercase, punctuation dropped, spaces to hyphens),
  so a renamed heading breaks every page that pointed at it.
- **Back-links are not decoration.** A page that only points outward is a leaf; the graph's value is
  that a reader starting at the map can reach every reference document, so each page links back to
  `docs/ARCHITECTURE.md` (or to the doc that owns its topic).
- **The gate sits in `ci-unit` right after `check-docs`** and is classified in
  `scripts/issue_bot_gates.py` as a deferred gate — `FAST_GATES` is the pinned #475 list and widening
  it is that issue's follow-up, not this one.
