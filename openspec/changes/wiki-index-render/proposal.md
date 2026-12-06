## Why

`agent-wiki/` is the fleet's memory, but it has no entry point. Measured at `origin/main`
`3b23f6c7c3334910bf03d27effa680fb81e8d210`: 1,225 notes, no `index.md`, no `log.md`, and the only
navigation is the date-sorted `CHANGES.md` table. A reader who wants "the current state of the
registry gate" has to grep 3 MB of prose. Karpathy's wiki pattern names exactly two backbone files:
an index of pages with one-line summaries, and a log of what the maintainer did.

## What Changes

- `scripts/wiki_index.py` renders `agent-wiki/index.md`, sectioned by topic, one line per active
  page with its issue references, and seeds `agent-wiki/log.md`.
- `make wiki-index-build` regenerates both artifacts; `make wiki-index-report` prints coverage and
  always exits 0; `make check-wiki-index` fails RED when the index is missing, stale, or out of
  sync with the pages on disk; `make wiki-log-append EVENT=<text>` is the only way a line reaches
  the log.
- `make check-wiki-index` joins the unit battery and the lane preflight.

## Out of Scope

Entity pages (`agent-wiki/entities/`) are issue https://github.com/asimov-agent/llgenie/issues/6195;
the archive directory is issue https://github.com/asimov-agent/llgenie/issues/6198. The renderer
skips those directories when they exist and lists nothing for them today.
