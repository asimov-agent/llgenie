# engine-build-dispatch-retry

## ADDED Requirements

### Requirement: a dispatch refused by a transient rate limit is retried within a bound

`scripts/engine_build_trigger.py` MUST retry the `gh workflow run` dispatch of a cell when the refusal
text names a rate limit, up to a finite number of attempts, pausing between attempts with a doubling
delay. A refusal whose text does not name a rate limit MUST NOT be retried. The constant that caps the
attempts MUST be a module-level name so the bound is readable and testable, and the failure the leg
prints MUST state how many attempts were spent.

WHEN a cell's dispatch is refused with a rate-limit message
THEN the same cell is dispatched again, and the cell is only declared missing after the bound is
exhausted.

#### Scenario: a throttled dispatch succeeds on the retry

- **Given** a fake `gh` chef whose first dispatch attempt answers `HTTP 403: API rate limit exceeded
  for installation` and whose second attempt answers success
- **When** the trigger leg runs `check` for the repinned cell
- **Then** the cell's dispatch is attempted more than once and the leg exits 0 with the producer run
  named for that cell
- **Test:** `tests/test_engine_build_trigger.py::test_a_rate_limited_dispatch_is_retried_until_the_run_appears`

#### Scenario: a genuine refusal is reported immediately

- **Given** a fake `gh` chef whose dispatch answers `HTTP 422: No ref found for: HEAD`
- **When** the trigger leg runs `check` for the repinned cell
- **Then** exactly one dispatch attempt is made for that cell and the leg reports the refusal text as
  the failure reason
- **Test:** `tests/test_engine_build_trigger.py::test_a_non_rate_limit_refusal_is_not_retried`

#### Scenario: the retry is bounded and the bound is visible

- **Given** a fake `gh` chef whose dispatch answers a rate-limit refusal on every attempt
- **When** the trigger leg runs `check` for the repinned cell
- **Then** the number of dispatch attempts equals the module's retry bound and never exceeds it, and
  the printed failure names the attempts spent
- **Test:** `tests/test_engine_build_trigger.py::test_the_retry_bound_is_finite_and_named_in_the_failure_line`
