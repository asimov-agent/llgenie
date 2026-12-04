# The frozen reaper defers a refused rerun (#5881)

**Issue:** [#5881](https://github.com/asimov-agent/llgenie/issues/5881)
**OpenSpec change:** `reaper-rerun-refusal` (capability `frozen-reaper-orphan`)

## What was verified

`scripts/ci_frozen_reaper.py` cancelled a frozen run and then reddened the lane when GitHub refused
the rerun with `cannot be rerun; This workflow is already running`. Measured on the `main` tip
`28282ddd8ee5386841f8b223fe546e6ff6a9f323`, scheduled run `47309364411` (job `reap`,
2026-12-04T09:44:59Z), cancelled run `47277057110`.

`_cancel_and_rerun()` now returns an outcome — `collapsed`, `deferred`, `retired` — and a refused
rerun is a deferral: the cancel stands, no rerun is launched, and the summary names it. Any other
rerun error still raises. The summary line separates collapsed, deferred and retired runs.

`tests/test_ci_frozen_reaper.py` carries two new cases: the negative control (a fake `gh` that
refuses the rerun — FAILS on the pre-fix tree with `SystemExit`, passes on the fix) and a genuine
`HTTP 403` rerun failure, which must still redden the lane.

## Decisions

- **Deferral, not failure.** The reaper's job is to stop a run occupying a concurrency slot; it did
  that. Refusing the retry is GitHub's concurrency group saying "one run is already going", which
  the next two-hour sweep handles.
- **The guard is narrow.** Only `cannot be rerun` matches; anything else stays fatal so a real API
  problem is never swallowed (the same discipline as #2295 and #3142).

## Current status

`tests/test_ci_frozen_reaper.py`: 13 passed. `make ci-frozen-reaper DRY=1` rc=0, `make lint` and
`make check-workflows` green on this tree.
