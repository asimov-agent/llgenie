# Weekly engine lane sweeps the whole matrix (issue #5875)

**Issue:** #5875 · **PR:** (this branch) · **OpenSpec:** `engine-bump-whole-matrix`

## What was verified

`engine-bump.yml` builds only the engine it bumps, so a cell of `scripts/engine_image.py::matrix()`
that is never bumped publishes only when the age probe (#5873) notices it slipped out of the
30-day retention window, or when a human dispatches `engine-build.yml`. The measured walk on
`origin/main` `e1b75855d` found `sglang`, `strata` and `tensorrt-llm` cells with no publish run in
45 days (#5867).

The weekly lane now carries a `whole-matrix` job, gated on `github.event_name == 'schedule'`, that
dispatches ONE `engine-build.yml` run with `push=true` and no engine/arch narrowing — the coalesced
full-matrix shape the fleet already uses (#2579) rather than 27 dispatches contending for the single
`engine-build-push` concurrency group (#2570). The job declares `actions: write` (#2259) and a
`timeout-minutes: 20` ceiling (#2317), and prints the cell count it is sweeping, read from the same
`make engine-build-matrix` target CI uses.

## Key decisions

- Schedule-only gating: a `workflow_dispatch` bump of one engine stays narrow, so a human bump never
  pays for a 27-cell rebuild (issue #5875 acceptance 2).
- The sweep dispatch is best-effort: a failed dispatch prints the rc and defers to the age sweep
  (#5873) rather than reddening the bump lane.
- Contract pinned by `tests/test_engine_bump_whole_matrix.py` (7 tests, hermetic): the event gate,
  the single coalesced dispatch, no per-cell loop, the scope declaration, the timeout, and the
  untouched per-engine bump leg.

## Status

`make -s lint`, `make -s check-workflows`, `make -s openspec-validate NAME=engine-bump-whole-matrix`
and the 7-test battery pass on this tree. The sweep itself runs on the weekly Monday 06:53 UTC clock;
its first whole-matrix wave is observable in `engine-build.yml` run history after the merge.
