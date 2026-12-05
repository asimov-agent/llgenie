## Why

A bump PR's trigger leg dispatches one `engine-build push=true` producer per repinned cell. When the
Actions installation token is momentarily rate-limited, every dispatch in the wave is refused in the
same second and the leg reports each cell as a MISSING VARIANT, reddening the PR. Measured 2026-12-05
on PR #6152: run 47561321590 (head `eedbedb45d`) logged 26 lines of `the dispatch never started a
producer run — HTTP 403: API rate limit exceeded for installation` and run 47555277542 (head
`b62cd3aa1`) logged 27 of the same. The leg cannot tell a transient throttle from a real refusal, so
the fleet's repinned images never get built and the registry keeps its frozen distro tags (issue #6155).

## What Changes

- A dispatch refused with a rate-limit message is retried for the same cell, up to a bounded number of
  attempts, with a doubling pause between attempts.
- A dispatch refused for any other reason is reported on the spot and is never retried.
- The failure line names the attempts spent, so a throttle is distinguishable from a genuine refusal.

## Impact

Affected specs: none (this refines the existing engine-build trigger behaviour).
Affected code: `scripts/engine_build_trigger.py` (`_dispatch_cell`),
`tests/test_engine_build_trigger.py`. No workflow file changes, no dispatch volume increase beyond the
bounded retries of a refused cell.
