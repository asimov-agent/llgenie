# trend-staleness

## ADDED Requirements

### Requirement: the freshness gate owns its exit codes in Python

`scripts/trend_staleness_issue.py` MUST offer a `gate` mode that performs ONE live staleness read and
applies the contract itself: exit 0 when the fixture is fresh or when a named drift was ticketed
(filed or already open), exit 2 when the read could not run, and exit 3 when the drift is named but
the refresh issue did not land. The `ci-hf-live` lane MUST invoke it through `make trend-freshness-gate`
and MUST NOT branch on a `rc == 1` value that GNU Make can never return for a failed recipe.

#### Scenario: a live drift is ticketed and the battery stays green

- **Given** the staleness read reports disagreeing cells (its exit-1 drift)
- **When** `make trend-freshness-gate` runs
- **Then** the deduped refresh issue is filed (or an already-open one is reused)
- **And** the gate exits 0
- **Test:** `tests/test_trend_staleness_issue.py::test_gate_tickets_drift_and_exits_zero`

#### Scenario: an unreadable read is loud

- **Given** the staleness read cannot run (fixture or live build unreadable)
- **When** the gate runs
- **Then** it exits 2 and files nothing
- **Test:** `tests/test_trend_staleness_issue.py::test_gate_reds_on_unreadable_read`

#### Scenario: a filing failure is loud

- **Given** the drift is named but the issue delivery fails
- **When** the gate runs
- **Then** it exits 3, never silently green
- **Test:** `tests/test_trend_staleness_issue.py::test_gate_loud_on_filing_failure`

#### Scenario: a fresh fixture exits 0

- **Given** every cell agrees with the live trending
- **When** the gate runs
- **Then** it prints the fresh verdict and exits 0
- **Test:** `tests/test_trend_staleness_issue.py::test_gate_green_when_fresh`
