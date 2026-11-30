# Capability: ci-monitor-no-checks

The CI monitor treats gh's documented "no checks reported" answer as an empty check list, not a
fetch failure, so one PR with no CI run cannot mask the rest of the incident snapshot.

## ADDED Requirements

### Requirement: the documented no-checks stderr is a normal empty answer

WHEN `gh pr checks` exits non-zero with `no checks reported on the <branch> branch`, THEN the
monitor records zero failing checks for that PR and continues reading the remaining incidents.

#### Scenario: Fetch.pr_checks tolerates the documented exit
Given a `Fetch` whose `run_checked` raises `ProcError` with stderr
`no checks reported on the 'ci/3452-fleet-sync-canonical' branch`,
When  `pr_checks(3462)` is called,
Then  it returns `[]` instead of raising.
- **Test:** `tests/test_ci_monitor.py::test_fetch_pr_checks_no_checks_returns_empty`

#### Scenario: build_snapshot keeps the real incidents
Given a fetch seam where one PR raises the documented no-checks error and a second PR has a failing
check bucket,
When  `build_snapshot(fetch)` runs,
Then  the snapshot contains the `PR-CHECKS` line for the failing PR and never
`MONITOR-ERROR gh-fetch-failed`.
- **Test:** `tests/test_ci_monitor.py::test_snapshot_keeps_incidents_when_one_pr_has_no_checks`

### Requirement: genuine fetch failures stay loud

WHEN a check read fails for any other reason (network, auth, HTTP 500, a differently-worded
stderr), THEN the failure still raises and `build_snapshot` still returns
`MONITOR-ERROR gh-fetch-failed`.

#### Scenario: a different stderr still fails the snapshot
Given a fetch seam whose `pr_checks` raises `RuntimeError("boom")`,
When  `build_snapshot(fetch)` runs,
Then  stdout is exactly `MONITOR-ERROR gh-fetch-failed` and the detail is on stderr only.
- **Test:** `tests/test_ci_monitor.py::test_fetch_failure_line`
