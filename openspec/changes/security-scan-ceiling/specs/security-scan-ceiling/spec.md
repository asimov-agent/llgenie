# Security-scan ceiling

## ADDED Requirements

### Requirement: The daily security-scan job declares the measured ceiling

The `scan` job of `.github/workflows/security-scan.yml` declares a `timeout-minutes` of at least
120 minutes. The bound is the measured one (issue #5892): run `47270596227` was killed at the
60-minute ceiling with `make security-issues` still in progress and reconcile/bumps/SARIF/SBOM/verdict
never reached. `make check-workflows` refuses a ceiling below it.

#### Scenario: a ceiling below the measured bound is a violation

Given a `security-scan.yml` whose `scan` job declares `timeout-minutes: 60`,
when `check_security_scan_ceiling()` runs over that tree,
then it returns one finding keyed `workflow-scan-ceiling` naming the file, the declared value and the
measured minimum of 120.

#### Scenario: the shipped lane passes the gate

Given the repository's own `.github/workflows/security-scan.yml`,
when `make check-workflows` runs,
then `check_security_scan_ceiling()` returns no finding and the OK line states the 120-minute ceiling.

#### Scenario: an unbounded scan job is still named

Given a `security-scan.yml` whose `scan` job declares no `timeout-minutes` at all,
when `check_security_scan_ceiling()` runs,
then it returns one finding stating that the job declares no ceiling.

### Requirement: Every tracker call the filing step makes is bounded

`scripts/security_issues.py` bounds each `gh` call with `GH_CALL_TIMEOUT` (60 seconds by default,
overridable through `SECURITY_ISSUE_CALL_TIMEOUT`). A call that does not answer within the bound
raises `SystemExit` naming the command and the bound — it is never swallowed and never left hanging.

#### Scenario: the helper passes the bound

Given a seam stub that records the timeout each call requests,
when `_gh(["issue", "list"], "o/r")` and `_gh_api(["repos/o/r/issues/labels"])` run,
then both record `GH_CALL_TIMEOUT`, and `GH_CALL_TIMEOUT` is greater than zero.

#### Scenario: a stalled call exits with its command named

Given a seam that raises `subprocess.TimeoutExpired`,
when `_gh(["issue", "comment", "7", "--body", "x"], "o/r")` runs,
then the step exits with a message containing `issue comment 7` and the timeout value.
