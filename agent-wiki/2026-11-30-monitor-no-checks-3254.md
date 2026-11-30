# Monitor: a no-checks PR no longer masks the board (#3254)

Measured at canonical `origin/main@45a4a9913b31d47ffd182f79c596c5aa7cdefce8`, fetched in this
run; `make ci-monitor-triage` at that tip emitted only `MONITOR-ERROR gh-fetch-failed` because
`gh pr checks 3462` exited 1 with `no checks reported on the 'ci/3452-fleet-sync-canonical' branch`.
The original repro PR #3252 has since merged; #3462 reproduced it, so the blind spot is recurring.

## What was verified against the spec

OpenSpec change `monitor-no-checks-tolerance`, scenarios with Given/When/Then markers and a
`- **Test:**` line each. Against the real API with the fix in place, `scripts/ci_monitor.py
--triage --dry` printed real incidents — MAIN-RED, three PR-CHECKS, four PR-MERGE, two PR-REVIEW —
instead of the single alarm. In the test container `tests/test_ci_monitor.py`: 28 passed.

## Decision

Use ONE predicate (`is_no_checks_error`) on gh's exact documented stderr, applied in both
`Fetch.pr_checks` and `fetch_incidents`. A PR with no CI run contributes an empty check list;
every other non-zero exit stays loud and still produces `MONITOR-ERROR gh-fetch-failed`. Keeping
the check at both seams means a fake/other fetch seam cannot collapse the snapshot either, while
the genuine-failure path (`test_fetch_failure_line`) is unchanged.

Not covered: the DIRTY/BEHIND PRs and cancelled main runs the restored snapshot now reveals are
separate work items; this change only restores the monitor's ability to see them.

## Status

Branch `fix/monitor-no-checks-pr-tolerance`; one ready-for-review PR closing #3254; no hand merge.
