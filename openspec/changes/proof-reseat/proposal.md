## Why

`check-pr-acceptance` (issue #2288) binds every `(proven: <cmd> rc=<n> <sha>)` clause to the PR's current
head. A lane that rebases therefore reddens its own body: the proof is real but the citation is the
pre-rebase sha. In one sweep, 28 clauses across 21 open PRs were stale after rebase, and each lane fixed
them by re-typing shas — a claim nobody measured.

## What Changes

- Add `scripts/reseat_proofs.py` with `report` (print the stale clauses, never fail) and `reseat`
  (re-run each command in the lane's worktree and rewrite the citation only when the rc reproduces).
- Expose both as `make pr-proof-report PR=<n>` and `make pr-proof-reseat PR=<n> WORKTREE=<path>`.

## Out of Scope

- Running the re-seater inside CI; it needs a lane's worktree, which CI does not have.
