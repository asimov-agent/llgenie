# Proposal: pr-body-wiki-line

## Why

`make wiki-context CHANGED=<paths>` now returns the pages a lane should read, and
`make lane-preflight` prints them (issue #6370, `scripts/wiki_orient.py`). Nothing records that the
read happened. Measured at `origin/main` `8dc5e591d` (the census in issue #6378): 0 of the open
agent PR bodies carry a `Wiki:` line, so a lane that consulted the 1,247-note corpus and a lane
that ignored it are indistinguishable to a reviewer. Karpathy's pattern only pays when the compiled
knowledge changes the decision that gets made; an unaudited read is not a decision.

## What Changes

- **ADDED: a bot PR body names the pages it read.** Every bot PR body carries a `Wiki:` line —
  the retrieved page paths, or `Wiki: none — the corpus has no record of this area` when the
  retrieval genuinely returns nothing. `make check-pr-hygiene`'s live-body family gains the
  `pr-body-wiki-line` finding, so a bot PR body without the line is RED.
- **ADDED: the preflight prints the line, copy-ready.** `make lane-preflight`'s wiki step prints
  the exact `Wiki:` line the body must carry, so a lane copies the verdict instead of inventing it.
- **MODIFIED: the ten lanes already open** get the line in their bodies, so the gate goes green on
  the board rather than holding the corpus behind it.

## Impact

- Affected specs: `wiki-orientation` (this change adds the body-record requirement).
- Affected code: `scripts/check_pr_hygiene.py` (finding + subcommand), `scripts/lane_preflight.py`
  (the printed line), `scripts/ci_unit.py` + `scripts/issue_bot_gates.py` (the roster and its
  classification), `.github/workflows/ci.yml` (the guard step), `mk/gates.mk` (the target),
  `tests/test_pr_hygiene.py`, `docs/BOTS.md`, the `agent-wiki/` note and its `docs/changes.d/` row.
- Affected GitHub state: issue #6378 is implemented by this PR; the deferred siblings of #6364
  stay their own issues.
