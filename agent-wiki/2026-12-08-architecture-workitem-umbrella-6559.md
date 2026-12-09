# The architecture leg files one umbrella, one row per scan (issue #6559)

## Verified against the spec

`openspec/changes/architecture-workitem-survey` — capability `issue-batching`. Four scenarios: a scan
with no umbrella files one, a later scan appends to the same umbrella, a closed umbrella is not
resurrected, and the mirrors describe the scan being published.

## The root cause, not the symptom

`scripts/architecture_bot.py` titled every issue with the scan stamp
(`docs(architecture): refresh docs/ARCHITECTURE.md for the tree at <stamp>`) and keyed its dedupe on
`<!-- architecture-bot:<stamp> -->`. A scan is therefore its own issue: measured 2026-12-08 against
`origin/main` `a4a50c7c5`, 45 issues carry that title (all closed) and 100 issues carry the marker.
That is the #2600 shape — one condition, reported once per run, until the board is unreadable.

## The decision

The class marker keys the umbrella; the stamp keys the row and stays in the row, so every existing read
of the stamp still matches. `publish()` calls `issue_batch.file_batch` instead of `gh issue create`.
`issue_batch._umbrella` gained `allow_closed` (default `True`); the architecture leg passes
`allow_closed=False`, because its umbrella is the live work item its own PR closes — re-opening a
resolved issue to stack a second refresh onto it would attach a PR to something GitHub already settled.

Before ticking, the body is re-rendered for the current scan and the accumulated rows are re-attached:
ticking an old scan's body would rewrite the mirrors against a commit the PR does not carry (#2632).

## Status

`scripts/architecture_bot.py` now routes through `scripts/issue_batch.py`;
`data/issue-producer-baseline.json` is empty and `make check-issue-producer-survey` reports OK. See
[[2026-12-08-issue-producer-batching-6549]] for the pattern this lane copies.

## Mistakes this lane made, so the next one does not

- Adding `import proc` to a scripts module is a cross-group import: `scripts/package-layers.json`
  must state the edge (`issue_batch -> proc`, with its reason) in the SAME commit, or
  `check-package-layers` reddens with `[cross-group]`. Every leg that joins the proc seam needs
  its edge stated before the gate runs.
- A test that patches the seam must patch the module object the producer resolves
  (`issue_batch.proc.run_checked`), not a separately imported `proc`: `import proc` and
  `from scripts import proc` are two module objects, so the fake never reached the call site and
  the test really called `gh` (404 against a test repo).
- A rebased lane that touches derived artifacts (fleet-doc stamps, wiki graph, gate roster) must
  re-render them (`make -s bots-targets-index`, `make -s wiki-graph`, `make -s wiki-index-build`)
  before the preflight, or the freshness gates report a count the tree no longer has.
