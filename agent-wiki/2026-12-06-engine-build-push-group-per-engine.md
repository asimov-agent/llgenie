# 2026-12-06 — engine-build publish runs serialise per engine (issue #6179)

## What changed

`.github/workflows/engine-build.yml` keyed every `push=true` run on one global concurrency group
(`engine-build-push`). The tag a run writes is `<pin8>-<hash8>-<variant>` inside the package
`llgenie/<engine>`, so only runs of the SAME engine can race on a tag. The group is now
`engine-build-${{ inputs.push == 'true' && format('push-{0}', inputs.engine) || format('build-{0}-{1}', inputs.engine, inputs.arch) }}`: publishing runs share a group per engine, build-only runs keep their per-selection key (#621).

## Evidence

Measured on PR #6152 (head `dc989b2791d8bfa9aa889f8331218388a6fb0d92`, 2026-12-05): a bump repinning
27 cells dispatched 27 producers into that single group — 47 `engine-build` runs `pending`, 1
`in_progress`, 3 of 52 completed runs concluded `success`, mean measured producer length 67.4 min.
27 serial builds is ~30 hours against `FANOUT_MAX_MINUTES = 240` (`scripts/engine_build_trigger.py:139`)
and a 250-minute trigger job window, so the trigger leg reported every cell of the wave as missing.

Verified in this change: `pytest tests/test_ci_concurrency.py tests/test_engine_build_trigger.py` (65
passed), `make check-workflows`, `make lint`, `make check-docs`,
`make openspec-validate NAME=engine-build-push-group-per-engine`.

## Decisions

- **Per engine, not per cell.** Per-cell grouping would let a fleet wave run 27 heavy builds at once;
  per-engine grouping bounds it to one build per engine while keeping the #917/#2294 guarantee exactly
  where the race actually is.
- **The wait arithmetic was not touched.** `FANOUT_MAX_MINUTES` and the trigger's failure reporting are
  the remaining half of the problem and are tracked as issue #6178 (a wave that cannot drain inside its
  bound reds every cell), and the stall-holder lookup — which is not scoped to the cell's engine — as
  issue #6180.

## Status

The lane changes only how GitHub orders runs it already dispatches; it dispatches nothing itself.
PR #6152's pins still publish through the registry lanes that GitHub fires on the merged fleet pins.
