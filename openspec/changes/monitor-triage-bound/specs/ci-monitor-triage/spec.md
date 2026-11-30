# ci-monitor-triage

Bounded, resumable routing of host CI monitor incidents to the run-failure reactor.

## ADDED Requirements

### Requirement: A triage tick routes at most the configured number of incidents

WHEN `triage_incidents` is called with `max_routes=N`,
THEN it MUST make no more than N `run_failure_reactor.route` calls and MUST still print a verdict line for every incident it does route.

#### Scenario: the cap stops routing and reports the remainder

Given a recorded board with more PR-CHECKS incidents than the cap,
When  triage runs with `max_routes=1`,
Then  exactly one routing verdict is printed and a `TRIAGE-PARTIAL` line names the remaining count and the next PR number,
And   no second `run_failure_reactor.route` call is made.

- **Test:** `tests/test_ci_monitor.py::test_a_route_cap_stops_after_n_and_reports_the_remainder`

#### Scenario: an unbounded tick still routes every incident

Given the same recorded board,
When  triage runs without a cap,
Then  every MAIN-RED and PR-CHECKS incident is routed as before,
And   no `TRIAGE-PARTIAL` line is printed.

- **Test:** `tests/test_ci_monitor.py::test_triage_routes_main_red_and_pr_check_incidents`

### Requirement: A following tick resumes past already-routed PRs

WHEN `triage_incidents` is called with `cursor=C`,
THEN PR incidents whose number is below C MUST be skipped without a routing call; C names the next PR to route.

#### Scenario: the second invocation covers the remainder

Given the cap emitted `TRIAGE-PARTIAL ... next=3013`,
When  triage runs again with `cursor=3013`,
Then  PR 3012 is not routed again and PR 3013 and later are routed,
And   marker dedupe keeps the total filed issues unchanged.

- **Test:** `tests/test_ci_monitor.py::test_a_resume_cursor_skips_already_routed_prs`

### Requirement: The make target exposes both knobs without changing snapshot mode

WHEN `make ci-monitor-triage` is invoked with `CI_MONITOR_MAX_ROUTES` and `CI_MONITOR_CURSOR`,
THEN the values MUST reach `--max-routes` and `--cursor`,
And  `make ci-monitor` MUST keep emitting its byte-stable snapshot unchanged.

#### Scenario: the make recipe forwards the knobs

Given a checkout of this change,
When  the triage recipe is read,
Then  it passes `--max-routes $(CI_MONITOR_MAX_ROUTES)` and `--cursor $(CI_MONITOR_CURSOR)`,
And  the `ci-monitor` recipe contains neither flag.

- **Test:** `CI jobs \`linux / lint\` and \`linux / unit\` -> \`make lane-preflight\` and \`python3 scripts/unit_tests.py run\``
