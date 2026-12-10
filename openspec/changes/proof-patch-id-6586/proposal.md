# Proposal: proof-patch-id-6586

## Why

A rebase onto a moved main rewrites every commit sha, so every `(proven: <cmd> rc=0 <sha>)` clause
names a sha that is no longer an ancestor of the head and `make check-pr-acceptance` reports
`tick-stale-head-unflagged` on the lane (issues #2288/#3108). Every merge to main makes every other
open lane BEHIND, so the board (33 open PRs at main `26cdf0058`) is re-seated by hand after each
merge, and each re-seat is a head move that stales the next proof. The proof is about the lane's
change; the gate binds it to a hash that changes when the base moves and the change does not.
GitHub issue: #6586.

## What Changes

- `scripts/check_pr_acceptance.py` gains `_lane_patch_id` (the `git patch-id --stable` of the diff
  from the merge-base with `origin/main` to the head) and `_proof_head_current`, the production
  seam that replaces the bare ancestry test: a cited token is current when it is an ancestor
  (unchanged #3108 rule), or equals the live patch-id (prefix of at least 12 characters), or is a
  still-present commit whose own change has the live patch-id.
- `PROVEN_HEAD_REF` accepts `at patch <id>` as a bound proof head, so the clause form
  `(proven: <cmd> rc=0 at patch <id>)` is judged by the same stale-head rule.
- `check_pr_acceptance.py patch-id` and `make lane-patch-id` print the live patch-id.
- Sha-bound clauses keep working exactly as today.

## Not covered

Re-seating clauses already written against shas: the re-seater lane owns that.
