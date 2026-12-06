# Change: Publish engine builds serialise per engine, not one global FIFO

## Why

`.github/workflows/engine-build.yml` puts **every** `push=true` run in one concurrency group
(`group: engine-build-push`, `queue: max`, issue #917/#2294). The race that group exists to prevent is
two runs writing the same tag — but a tag is `<pin8>-<hash8>-<variant>` inside the package
`llgenie/<engine>`, so runs of *different* engines can never overwrite each other's image.

Measured on PR #6152 (head `dc989b2791d8bfa9aa889f8331218388a6fb0d92`, 2026-12-05), a bump that repins
27 cells dispatched 27 producers into that one group: **47** `engine-build` runs sat `pending` with one
`in_progress`, only 3 of the 52 completed runs on the head concluded `success`, and the drain needed
~30 hours (mean measured producer length 67.4 min) against a fan-out bound of 240 minutes and a
250-minute trigger job window. The lane cannot ship: the trigger reports every cell of the wave as a
failure (issue #6178).

## What Changes

- The `concurrency.group` of `engine-build.yml` keys a publishing run on the **engine**: `push-<engine>`.
  A build-only run keeps its per-selection key `build-<engine>-<arch>` (#621).
- `queue: max` and `cancel-in-progress: false` are unchanged: two dispatches of one engine still
  queue FIFO, which is the runner-pool bound a fleet wave needs (#2294).
- `tests/test_ci_concurrency.py` evaluates the group expression for real dispatches instead of
  grepping it: different engines must land in different groups, one engine's cells must share one.

## Impact

A fleet wave drains as the longest per-engine chain instead of as one queue, so the registry can catch
up with the committed pins. Nothing here dispatches a build; it changes only how the runs GitHub
already dispatches are ordered. The trigger's wait arithmetic still under-covers a wide wave — that is
issue #6178, filed separately.
