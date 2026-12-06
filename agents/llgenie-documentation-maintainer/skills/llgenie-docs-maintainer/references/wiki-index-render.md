# The wiki index and log are rendered, not written (issue #6194)

`agent-wiki/` is a corpus of ~1,226 notes. Two files in it are generated artifacts and must never be
hand-edited:

- `agent-wiki/index.md` — the topical entry point: one section per topic, one line per page
  (`[title](<file>.md) — <date> — #<n>, #<m>`), newest first inside each section. `entities/` and
  `_archive/` are their own sections when they exist.
- `agent-wiki/log.md` — the maintenance log: one dated line per action the lane took.

## The four targets

| Target | Behaviour |
|---|---|
| `make wiki-index-build` | Renders `index.md` from the notes on disk and appends one dated line to `log.md` recording the render |
| `make wiki-index-report` | Prints the topic census and every coverage defect; always exits 0 — a report that can block is a report nobody runs |
| `make wiki-log-append EVENT=<text>` | The only sanctioned way a line reaches the log; an empty `EVENT` exits 2 |
| `make check-wiki-index` | Fails RED on a missing index, an index that does not byte-match the render, a link to a page that is gone, a note the index does not name, or a log with no dated entry |

`make check-wiki-index` runs in `ci-unit` immediately after `make check-docs`, so a note added
without a re-render reddens the battery rather than rotting the index.

## The four failure modes the check distinguishes

- `index-missing` — the artifact was never rendered.
- `index-stale` — someone edited the generated file; the render is the definition of correct.
- `index-dangling` — the index links a page that no longer exists.
- `index-unlisted` — a note exists that the index does not name.

Each is a separate finding so a red run says which one, not just "the index is wrong".

## When to run it

Any PR that adds or renames an `agent-wiki/*.md` note re-runs `make wiki-index-build` in the same
commit batch, then `make check-wiki-index` before the push. A PR that only edits prose elsewhere
does not need to. If the index is stale on `main`, fix it as its own commit — do not fold a
200 KB regenerated artifact into an unrelated diff.
