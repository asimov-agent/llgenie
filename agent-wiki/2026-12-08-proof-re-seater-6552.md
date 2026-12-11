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

## Mistakes this lane made, so the next one does not

- `check-proc-gate` counts every `subprocess.run` in `scripts/`, including a one-line `gh api`
  write-back. The seam's `run_ok(cmd, cwd=..., timeout=..., input=...)` covers argv, cwd, timeout
  and stdin — a shell string has to be `shlex.split` before it reaches the seam.
- A new scripts module must be placed in a group of `scripts/package-layers.json`; an unplaced
  module has "no border to respect" and the gate fails.
- Two lanes shipped the same capability (`scripts/reseat_proofs.py` in #6557 and #6576): a lane
  must check the board for an existing implementation before adding a file with the same name,
  or the merge lane lands two copies of the same seam.

Related record: [[2026-11-01-bind-proof-1293]]
