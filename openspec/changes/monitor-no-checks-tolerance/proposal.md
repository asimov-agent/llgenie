# Change: Tolerate a no-checks PR in the CI monitor snapshot

## Why

At `origin/main 45a4a9913b31d47ffd182f79c596c5aa7cdefce8`, `make ci-monitor-triage` emits only
`MONITOR-ERROR gh-fetch-failed`: `gh pr checks` exits 1 with
`no checks reported on the 'ci/3452-fleet-sync-canonical' branch` for an open PR with no CI run,
`Fetch.pr_checks` raises through `run_checked`, and the single try/except in `build_snapshot`
replaces every real incident with one opaque alarm. The original repro PR #3252 has since merged;
PR #3462 reproduces it, so the blind spot is recurring (issue #3254).

## What Changes

1. Add one shared predicate recognising gh's documented `no checks reported on the <branch> branch`
   stderr, and use it in both `Fetch.pr_checks` and the `fetch_incidents` seam.
2. A no-checks PR contributes an empty check list; any other non-zero exit stays loud and still
   produces `MONITOR-ERROR gh-fetch-failed`.
3. Add regression tests with strict Given/When/Then markers in `tests/test_ci_monitor.py`.

## Capabilities

### New Capabilities

- `ci-monitor-no-checks`: the monitor distinguishes "this PR has no CI run" from "the read failed".

### Modified Capabilities

- `ci-monitor-snapshot`: `fetch_incidents` tolerates the documented no-checks error per PR.

## Impact

`scripts/ci_monitor.py`, `tests/test_ci_monitor.py`. Snapshot output for ordinary PRs is unchanged;
the only behaviour change is that a no-checks PR no longer masks the rest of the board.
