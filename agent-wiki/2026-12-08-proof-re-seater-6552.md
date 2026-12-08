# 2026-12-08 proof re-seater (issue #6552, PR #PENDING)

## What was verified

`scripts/reseat_proofs.py` re-runs every `(proven: <cmd> rc=<n> <sha>)` clause in a PR body inside that
lane's worktree and rewrites the sha only when the command reproduces its recorded rc. Four tests cover
the stale-found, the reproduce, the no-longer-reproduce and the idempotence cases. Measured on the open
board 2026-12-08: 28 clauses across 21 PRs cited a head other than the live one after rebasing.

## Key decision

Re-citing a sha without running the command is a forgery the gate cannot detect, so the target refuses
to rewrite a clause it cannot reproduce and exits 1 instead.

## Status

Landed on `feat/proof-reseat-6552`; the ledger row `proven-clause-sha-drift` points at this target.
