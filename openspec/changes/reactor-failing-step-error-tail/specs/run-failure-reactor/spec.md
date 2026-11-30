# reactor-failing-step-error-tail

## MODIFIED Requirements

### Requirement: the reactor's Technical tail carries the failing step's error, not post-job cleanup

`scripts/run_failure_reactor.py::failing_log_tail` MUST return the failing step's logged error for a
job log whose last `LOG_TAIL_LINES` non-blank lines are post-job cleanup (artifact upload, `Post job
cleanup`, Node deprecation). It MUST prefer the last error-bearing failing-step block (a
`##[group]Run ...` block when group markers are present, otherwise a bounded window around the last
error line), MUST omit post-job cleanup lines from the selected tail, MUST keep the 40-line cap, and
MUST keep the loud-note fallback for a missing job id or an unreadable log. When no error line is
detectable, the raw tail is returned unchanged.

WHEN the reactor reads a failed job log whose trailing lines are cleanup
THEN the tail it embeds in the tracker contains the failing step's error line and no cleanup line

#### Scenario: a tracker names the error instead of the artifact upload

- **Given** a failed job log with `[check-pr-acceptance] 5 violation(s)`,
  `make: *** [mk/gates.mk:161: check-pr-acceptance] Error 1` and `##[error]Process completed with
  exit code 2` followed by at least 40 lines of artifact upload and `Post job cleanup`
- **When** `failing_log_tail()` reads the log and the reactor renders the issue body
- **Then** the returned tail and the rendered `## Technical` section contain the error lines and do
  not contain `Post job cleanup`, `successfully uploaded` or a Node deprecation warning
- **Test:** `tests/test_run_failure_reactor.py::test_failing_log_tail_surfaces_the_failing_step_error_over_cleanup`
- **Test:** `tests/test_run_failure_reactor.py::test_a_filed_tracker_quotes_the_failing_step_error_not_cleanup`

### Requirement: the tracker's wording describes the quoted error, not a raw tail

`issue_body` MUST NOT describe the embedded text as a raw log tail: the acceptance criterion says
the class comes from the failing step's logged error in the Technical section, and the Technical
section labels the block as the failing step's error with post-job cleanup omitted.

#### Scenario: the tracker's own instructions match what it embedded

- **Given** a tracker rendered for a failed job with a detectable error
- **When** a reader follows criterion 1 ("from the failing step's logged error in the Technical
  tail")
- **Then** the Technical section actually quotes that error and says cleanup was omitted
