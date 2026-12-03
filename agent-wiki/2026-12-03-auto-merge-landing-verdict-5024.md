# auto-merge landing verdict: two halves, two exit codes (issue #5024, PR #5026)

## What was wrong (measured)

`make auto-merge` ended with the closure read, so the merge step's exit code carried whatever
`scripts/verify_closure.py` returned. Run `46992887298` (job `merge`, head `72576418fa6b`,
2026-12-02T23:15:41Z) merged PR #5021, printed `[verify-closure] #5015: OPEN`, and exited 1 — the lane
reported a landing that landed as a failed landing. Issue #5023 fixed the read itself (a bounded settle
window); #5024 is the verdict's shape: a merge failure and a closure failure were indistinguishable.

## Decision

Split the landing verdict in `scripts/auto_merge.py`:

- `LANDING_OK = 0` — the merge landed AND every claimed closing reference is closed.
- `CLOSURE_UNVERIFIED = 3` — the merge landed; the keyword did not bind. The merge is not the failure.
- `NOT_MERGED = 2` — the PR never merged.

`landing_verdict(gh, repo, pr, merged)` is the single place those codes are produced, and it prints which
half failed. `--closure-step` (CI lane) makes the merge step exit on the merge decision alone and write
`landed=true|false` to `$GITHUB_OUTPUT`; `.github/workflows/auto-merge.yml` gives the closure read its own
step, `if: steps.merge.outputs.landed == 'true'`. `scripts/verify_closure.py`'s docstring now states its
own contract (`0`/`1`/`2`) so the two halves cannot be conflated again.

## Verified

- `pytest tests/test_auto_merge.py -k "landing or landed or closure or workflow"` — 18 passed, rc=0.
- New cases: landed+verified → 0; landed+unbound → 3 naming the closure half; never merged → 2; the merge
  step with `closure_step=True` exits 0 and emits `landed=true` and makes NO issue read; a refused merge
  emits `landed=false`; the workflow pins `id: merge`, `CLOSURE_STEP=1`, the gated `verify-closure` step and
  its order after the merge; `docs/BOTS.md` states the codes.
- Negative control kept: without `--closure-step` the same head still reddens — with code 3, never 1.

## Status

OpenSpec change `auto-merge-landing-verdict`. Branch `fix/auto-merge-landing-verdict`, PR #5026 open; CI driving it to auto-merge.
