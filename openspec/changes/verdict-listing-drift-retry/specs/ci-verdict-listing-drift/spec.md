# ci verdict listing drift

## ADDED Requirements

### Requirement: A listing walk that falls short is re-walked before it is refused

`scripts/ci_verdict.py::branch_runs` and `scripts/ci_verdict.py::check_runs_of` must treat a walk that
ends with fewer rows than the `total_count` it read as a snapshot race, not as truncation: they re-walk
the listing (bounded by `DRIFT_RETRIES`, measured three walks, spaced by `VERDICT_DRIFT_RETRY_DELAY`) and
refuse only when **every** walk falls short of its own reported `total_count`. The refusal keeps the
#1582/#1610/#2156 wording — `a truncated listing cannot be a verdict` — naming the final attempt's
numbers. A short walk prints a `listing drift` line so the CI log records what the verdict saw.

#### Scenario: a run listing that gains a run mid-walk still reaches a verdict

Given a branch whose first walk reports `total_count: 487` while its pages can only deliver 486 rows,
and whose second walk reports `total_count: 486` and delivers all 486 rows,
When `branch_runs("o/r", "fix/x")` walks the listing,
Then it returns the 486 rows and raises nothing, printing a `listing drift` line naming the first
attempt's shortfall.
- **Test:** `tests/test_ci_verdict.py::test_a_run_listing_that_drifts_mid_walk_is_re_walked_not_refused`

#### Scenario: a genuinely short listing is still refused after the re-walks

Given a branch whose every walk reports `total_count: 150` and delivers only 100 rows,
When `branch_runs("o/r", "main")` walks the listing,
Then it raises `RuntimeError` naming `truncated listing` and the last attempt's `150` / `100` numbers —
a short listing is never a verdict.
- **Test:** `tests/test_ci_verdict.py::test_a_genuinely_short_run_listing_is_refused_after_the_bounded_re_walks`

#### Scenario: the re-walk is bounded

Given a listing that drifts forever (every walk short by one),
When `branch_runs("o/r", "main")` walks it,
Then it performs exactly `DRIFT_RETRIES` walks and then refuses — the verdict never loops on a drifting
listing.
- **Test:** `tests/test_ci_verdict.py::test_the_drift_re_walk_is_bounded_by_drift_retries`

#### Scenario: the head's check-run listing gets the same tolerance

Given a head whose first check-run walk reports `total_count: 192` and delivers 191 rows, and whose
second walk reports `total_count: 191` and delivers all 191,
When `check_runs_of("o/r", head_sha)` walks the listing,
Then it returns 191 rows without refusing.
- **Test:** `tests/test_ci_verdict.py::test_a_check_run_listing_that_drifts_mid_walk_is_re_walked`

#### Scenario: the verdict's own guard wording survives

Given a run whose branch listing is genuinely truncated,
When the judge reaches the guard,
Then the failure the operator sees still reads `a truncated listing cannot be a verdict`, so every
existing consumer of that string (the reactor, the tests, the sweep) keeps working.
- **Test:** `tests/test_ci_verdict.py::test_a_genuinely_short_run_listing_is_refused_after_the_bounded_re_walks`
