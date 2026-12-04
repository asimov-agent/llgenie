## Why

`engine-bump.yml` runs on the weekly clock (`53 6 * * 1`) and only ever builds the engine it bumps:
its PR's CI builds the images of that engine. A walk of `engine-build.yml` runs on `origin/main`
`e1b75855d61a356b7780451849246a2ae3c78c3f` showed publish artifacts for a subset of the 27
engine x variant cells — `sglang`, `strata` and `tensorrt-llm` cells had no publish run at all in
45 days (issue #5867). The age-driven sweep added by issue #5873 rebuilds a cell only after it has
left the 30-day retention window, and it is bounded by a 7-day cooldown, so a cell that publishes
once a month spends most of the month outside the window and the coverage census has to lean on the
daily lane's own scan for it.

Issue: https://github.com/asimov-agent/llgenie/issues/5875

## What Changes

- Add a whole-matrix job to the weekly engine lane: when the lane runs on its `schedule` trigger,
  it dispatches ONE `engine-build.yml` run with `push=true` and no engine/arch narrowing, which is
  the coalesced full-matrix shape (issue #2579) — one dispatch, one runner wave, every cell of
  `scripts/engine_image.py::matrix()`.
- The dispatch is bounded: it never fires on a `workflow_dispatch` of the bump lane (a human-driven
  bump of one engine stays narrow), and it never emits 27 individual dispatches (issue #2570).
- Pin the contract with tests: the job exists, is gated on the schedule event, declares
  `actions: write`, carries a bounded `timeout-minutes` (issue #2317), and names the coalesced
  full-matrix dispatch rather than a per-cell one.

## Impact

- Affected specs: `engine-publish-cadence` (new capability)
- Affected code: `.github/workflows/engine-bump.yml`, `tests/test_engine_bump_companions.py`
- No engine image is built in this change; the publish is performed by `engine-build.yml`, the
  producer that already owns registry write.
