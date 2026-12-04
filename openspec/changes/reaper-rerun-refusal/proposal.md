# The frozen reaper defers when GitHub refuses the rerun

## Why

`scripts/ci_frozen_reaper.py` cancels a frozen run and then re-runs it in the same breath. GitHub refuses
the rerun when the workflow already has a run in flight: measured on `main` tip `28282ddd8`, scheduled run
`47309364411` (job `reap`, step "Collapse a run stuck in_progress past its threshold", 2026-12-04T09:44:59Z)
printed

```
[frozen] gh run rerun 47277057110 failed (1): run 47277057110 cannot be rerun; This workflow is already running
make: *** [mk/ci.mk:13: ci-frozen-reaper] Error 1
```

The cancel succeeded — the wedge was cleared — and only the retry was refused. The script treats that
refusal as fatal (`_gh` raises `SystemExit`), so the whole lane reddens on `main` for a condition the
reaper cannot control and does not need to control: the workflow's own concurrency group says "one run is
already going", and the next two-hour tick gets its chance.

This is the same class the repo already fixed for the cancel half: issue #2295 made ci-requeue's
"cannot be retried" a deferral instead of a red, and issue #3142 made a refused *cancel* of an
already-completed run a recorded non-event. The rerun half never got the same treatment.

## What changes

- `_cancel_and_rerun()` catches a refused rerun and classifies it: "cannot be rerun" / "This workflow is
  already running" is a **deferral** — the run was cancelled, no rerun is launched, and the line names the
  run so the next sweep sees it.
- Any other rerun failure still raises, exactly as before: a real API failure is not swallowed.
- The summary line reports deferred runs separately from collapsed ones, so a green lane says what it
  actually did.

## Capabilities

- `frozen-reaper-orphan`: a refused rerun is a recorded deferral, not a lane failure.

## Impact

`main` stops going red on a concurrency race the reaper already resolved by cancelling. No threshold,
grace, or cancel behaviour changes; the orphan-evidence path is untouched.
