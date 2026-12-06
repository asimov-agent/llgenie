# 2026-12-06 — the agent wiki gets a rendered entry point: index.md and log.md (issue #6194)

## What was done
- `scripts/wiki_index.py` (stdlib only, no subprocess) censuses `agent-wiki/*.md`, classifies each
  note by the first topic its title or stem names, and renders `agent-wiki/index.md`: one section
  per topic, newest first inside each, one line per page with its date and `#<n>` references.
  `entities/` and `_archive/` are separate sections when they exist (issues #6195, #6198).
- `agent-wiki/log.md` is seeded and every build appends one dated line to it;
  `make wiki-log-append EVENT=<text>` is the only other way a line reaches it.
- Four Make targets in `mk/gates.mk`: `wiki-index-build`, `wiki-index-report` (prints, always
  exits 0), `wiki-log-append` and `check-wiki-index` (fails RED on a missing index, a hand-edited
  index that does not match the render, a dangling link, an unlisted note, or an empty log).
- `make check-wiki-index` joins `scripts/ci_unit.py` directly after `make check-docs`; the roster
  count moves 59 -> 60 in `tests/test_ci_unit_stage.py`, and the gate is classified DEFERRED in
  `scripts/issue_bot_gates.py`. `scripts/wiki_index.py` sits in the "Structural gates" layer of
  `scripts/package-layers.json`.
- `docs/BOTS.md` carries the lane section and the generated target table; the documentation lane's
  skill points at `references/wiki-index-render.md`.

## Verified
- `make check-wiki-index` rc=0 at this tree: "1225 active page(s) all listed, 1 log entry/entries".
- `make wiki-index-report` rc=0: 1,225 active pages in 13 topics.
- `pytest tests/test_wiki_index.py` — 11 tests: determinism of the render, missing index red,
  hand-edited index stale, note added after the render unlisted, deleted page dangling, headingless
  note indexed by stem, report never fails, append writes exactly one dated line and rejects an
  empty event, entity/archive pages are sections not notes, domain notes never fall into the
  fallback bucket.
- `make -s check-docs` rc=0 with `docs/changes.d/index.md` and `docs/changes.d/log.md` added, so
  the generated artifacts are themselves indexed.

## Decisions
- Grandfathering is not needed: the index is derived from the corpus, so it cannot lag silently.
- A topic taxonomy ordered specific-domain first keeps engine, registry and instruction notes out of
  the CI and gate buckets; the fallback bucket is reported, not hidden.
