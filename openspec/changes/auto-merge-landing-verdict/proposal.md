# auto-merge-landing-verdict — proposal

Issue: [#5024](https://github.com/asimov-agent/llgenie/issues/5024)

## Why

`make auto-merge` (issue #482: `scripts/auto_merge.py` + `scripts/verify_closure.py`) ends with the
closure read, so its exit code is whatever that read returns. A merge that succeeded but whose closing
keyword had not bound exits `1` — the same code as any other failure — and the whole landing lane reddens
with `make: *** [mk/bots.mk:357: auto-merge] Error 1`. Measured 2026-12-02 on run 46992887298 (job
`merge`, head `72576418fa6b`): the PR merged, `[verify-closure] #5015: OPEN` printed, the job died, and the
reader cannot tell that a merge actually happened (issue #5023 filed the async-close half of that run).

The landing has two halves — the merge, and the proof that the merge closed what it claimed. Today one
exit code carries both, so the lane reports a landing that landed as a failed landing, and the red run
points at a phantom merge failure instead of the real defect (the unbound keyword).

## What Changes

- `scripts/auto_merge.py`: every merge path ends in `landing_verdict(gh, repo, pr, merged=True)`, which
  prints the landing as two named halves and returns its own exit code: `0` = landed **and** the closing
  references verified, `3` = landed but the closure read failed (the landing is not the failure), `2` = the
  PR is not merged (the merge half failed). `1` is no longer a landing code.
- `scripts/auto_merge.py`: a `--closure-step` flag makes the merge decision its own exit path — the merge
  step exits on the merge alone (`0` landed or deferred, `2` the merge half failed) and writes
  `landed=true` to `$GITHUB_OUTPUT` when a merge landed; the closure read then runs as a separate step.
- `mk/bots.mk`: the `auto-merge` target passes `--closure-step` when `CLOSURE_STEP=1`, so the CI lane uses
  the split and local/other callers keep the inline read.
- `.github/workflows/auto-merge.yml`: the merge step gets `id: merge` and `CLOSURE_STEP=1`; a new step
  `verify the merged PR closed its issues` runs `make verify-closure PR= REPO=` gated on
  `steps.merge.outputs.landed == 'true'`, so the failing step names the half that failed.
- `scripts/verify_closure.py`: the docstring states the closure-half contract (0 verified, 1 an open
  reference, 2 not merged) and that the landing lane reads it as the second half, never as the merge result.
- `tests/test_auto_merge.py`: the merged-but-unverified path returns `3` and prints the landing line, a
  not-merged read returns `2`, `--closure-step` exits `0` for a landed merge with an open reference and
  writes `landed=true`, and the workflow pins the separate closure step.
- `docs/BOTS.md` and `README.md`: the landing lane is described as two steps with the two exit codes.

## Benefit

A landing that merged reports the merge as landed. When the closure read fails, the job's status names
that step — `verify the merged PR closed its issues` — and the exit code says which half failed, so the
run points at the actual defect (an unbound closing keyword) instead of a merge that did happen.
