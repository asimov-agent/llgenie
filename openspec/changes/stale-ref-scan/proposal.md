## Why

`git ls-remote origin` reports 1652 refs on this repository (issue #4993). Most of them are
retired bot experiments — `pr/2082`, `prh/2082`, `prhead/2082`, `ghpr/1269`, `live/pr2082`,
`pr2357` — whose tips are commits no longer reachable from `origin/main`. Dead history that
stays resolvable keeps credential-shaped fixtures inside those commits fetchable, which is
what made the main lint red nondeterministically in #4992: the `secret-scan-history` job
fetched 124 refs on some runs and only 88 on others, so gitleaks saw fixtures it had not
seen before.

`make stale-branch-cleanup` already deletes branches that were delivered through a PR, but
it works from the PR list: a scratch ref with no PR attached at all is invisible to it, so
the 1652-ref bloat survives every sweep.

## What Changes

- Add `scripts/stale_ref_scan.py`: read every ref from `git ls-remote origin`, keep only the
  bot scratch shapes (`pr/N`, `prh/N`, `prhead/N`, `ghpr/N`, `live/prN`, `prN`), drop any ref
  whose tip is an ancestor of the main tip, and drop any ref that an open pull request heads.
  What remains is the offender list.
- Wire it as `make stale-ref-scan` (prints) and `make stale-ref-scan GC=1` (deletes, one
  `git push origin --delete` per ref). `gc` refuses to run when the open-PR set cannot be
  read — an unknown set is not an empty set.
- Cover the three guard rules with `tests/test_stale_ref_scan.py`, discovered by the hermetic
  unit suite.

## Not covered

- Deleting refs is not automated on a schedule: the sweep prints, a human runs `GC=1`. Filing
  a scheduled lane for it is out of scope (issue #2701 keeps schedules to the allow-list).
