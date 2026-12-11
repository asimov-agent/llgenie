# error-ledger

The compiled record of every refactoring mistake this repository has made more than once, kept as
data so the next lane reads the rule instead of rediscovering the defect (issue #6551).

## What it is

`data/error-ledger.json` is the ledger of record. Each row carries the gate that caught the mistake,
the symptom as it appeared in a CI log, the root cause, the make target that now guards it, and a
status of `resolved` or `open`. `make error-ledger-report` prints it and exits 0;
`make check-error-ledger` fails closed on an incomplete row, a guard that is not a real target, or an
open row older than the 14-day grace window.

## The rows it holds

- `census-pointer-restamp` — a measurement sha re-stamped without re-counting (issue #6363)
- `fleet-stamp-no-renderer` — no target renders the fleet claim block, so every lane that adds a
  make target reddens four documents (issue #6548)
- `generated-table-hand-edit` — rows hand-added to the generated `docs/BOTS.md` table (issue #681)
- `conflict-union-filter-silence` — an mawk filter that silently emptied `agent-wiki/log.md`
  (issue #6513)
- `proven-clause-sha-drift` — acceptance proofs pinned to a head that a rebase moved (issue #2288)
- `ac-mirror-mismatch` — acceptance ticks in the PR body with no mirror in the commit text
  (issue #2509)
- `dirty-tree-preflight` — a gate verdict taken before the tree was committed (issue #1058)
- `head-sha-copied-blind` — a body whose proof sha was replaced with the head without re-running the command (issue #2288)
- `gh-head-parse-void` — a sweep that string-splits `gh`'s output reads an empty head sha and
  silently skips every lane (issue #6557)
- `derived-artifact-hand-union` — generated files union-resolved by hand during a rebase, which
  deletes the blank lines before headings and truncates the census stamp (issue #6493)

## Who keeps it

The lanes that own the gates it cites — [[llgenie-documentation-maintainer]] for the docs and wiki
stages, [[llgenie-ci-pipelines-maintainer]] for the gate wiring in `mk/gates.mk` and
`scripts/ci_unit.py`, and [[llgenie-planner]] for the sweep that re-bases a lane onto `origin/main`.

## Sources

- [index](../index.md)
- [2026-12-08-error-ledger-6551](../2026-12-08-error-ledger-6551.md)

The rows themselves are in `data/error-ledger.json`, the file this page is compiled from.
