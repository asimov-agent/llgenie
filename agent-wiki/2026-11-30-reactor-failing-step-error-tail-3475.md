# 2026-11-30 — run-fixer tracker quoted cleanup instead of the failing step's error (issue #3475, PR #TBD)

## What was verified

- At freshly fetched canonical `origin/main=c29efe97416a0b381be4722871fc70a625f94bbd` (AGENTS.md
  109563b/1602l), `scripts/run_failure_reactor.py::failing_log_tail` returned the last 40 non-blank
  lines with no error filter. Issue #3466's tracker at that tree embedded artifact-upload output,
  `Post job cleanup`, git config and a Node deprecation warning; the real cause —
  `[check-pr-acceptance] 5 violation(s)` plus `make: *** [mk/gates.mk:161: check-pr-acceptance] Error 1`
  (run `46377552508`, job `141711818998`, head `fd1323690868`) — was absent.
- NEGATIVE CONTROL on the pre-fix tree, with only the new tests added:
  `python3 -m pytest tests/test_run_failure_reactor.py -q -k 'failing_log_tail_surfaces... or filed_tracker_quotes...'`
  → `2 failed, 36 deselected`; both failures show the cleanup-only tail where the `make: ***` line
  should be.
- On the fixed tree the same command → `2 passed, 36 deselected`. The broader reactor / issue-body /
  ci-monitor / acceptance suites → `177 passed in 17.68s`.

## Decision

`failing_log_tail()` now selects a bounded window around the LAST error line, cuts back to the
`##[group]Run ...` marker of the failing step when it is in that window, and strips post-job cleanup
before the 40-line cap. With no detectable error the old raw tail is kept, and a missing job id or
unreadable log still yields the loud note. `issue_body()` labels the quoted block as the failing
step's error with cleanup omitted; the failure-class criterion now says that error is *quoted in*
the Technical tail. No routing, dedupe, claim, dispatch or security-scan behaviour changed, and no
gate was weakened.
