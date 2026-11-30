# Stale-branch delivery proof — name the residue, keep every deletion consent-gated

## Why

At `origin/main` `b8780ff17141dad8edc54a399ad1e833801ca7d8` (issue #3448) a read-only audit
measured 44 remote branches at least 3 days old whose tips are ahead of main and which no PR names.
`python3 scripts/stale_branch_cleanup.py --repo asimov-agent/llgenie` printed all 44 as
`KEEP … unreachable — kept (commits not in main, PR NONE)` on every daily run: 28 are
`agent/issue-<n>-*` second vehicles whose work shipped through a different PR, and 16 have no
issue-number vehicle and need an owner disposition. The cleanup report cannot tell "delivered under
another PR" from "unproved residue", so the board never distinguishes a stale ref from live work.

## What changes

`scripts/stale_branch_cleanup.py` gains a positive delivery predicate for a different PR vehicle:
the branch name's issue number is named by a commit already on main AND that main commit changes at
least one path changed by the branch tip. Only positive proof moves an otherwise-eligible branch to
`WOULD-DELETE`; a compare status of `ahead`/`diverged` with no PR and no proof is reported as a named
`unproved-residue` class (ahead-of-main / no-PR / no-delivery-proof) with a count, its head sha and
its age, and an explicit owner-disposition note. Branches with an open PR or younger than the age
threshold are never candidates and never residue. Report-only stays the default; `APPLY=1` (the
Makefile's `--apply` spelling) remains the sole mutating spelling, and no open-PR or young branch is
ever deleted. The 16 no-vehicle branches remain an OWNER disposition — reported, never auto-deleted.
`tests/test_stale_branch_cleanup.py` gains a positive different-PR test and negative controls for an
open PR and a branch younger than the threshold; existing output assertions follow the renamed class.
