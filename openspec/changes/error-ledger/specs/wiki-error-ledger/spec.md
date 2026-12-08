## ADDED Requirements

### Requirement: The repository keeps an error ledger of recurring refactoring mistakes

The repository SHALL maintain `data/error-ledger.json`, one row per observed mistake class, with the
gate that caught it, the symptom, the root cause, the guarding make target, a status of `resolved` or
`open`, and the date it was observed.

#### Scenario: A mistake class is recorded

- **Given** a gate caught a mistake that a lane caused by hand-editing a derived artifact
- **When** the lane records the class in `data/error-ledger.json`
- **Then** the row carries `id`, `gate`, `symptom`, `root_cause`, `guard`, `status` and `observed`

#### Scenario: The ledger is printed

- **Given** the ledger contains rows
- **When** `make error-ledger-report` runs
- **Then** it prints the census and every row and exits 0

### Requirement: The ledger gate fails closed on an incomplete or stale row

`make check-error-ledger` SHALL exit non-zero when a row is missing a required field, carries a status
outside `{resolved, open}`, names a guard that the Makefile does not define, remains `open` past the
14-day grace window, or is absent from `agent-wiki/entities/error-ledger.md`.

#### Scenario: A guard names a target that does not exist

- **Given** a ledger row whose `guard` is not a target defined in the Makefile or `mk/*.mk`
- **When** `make check-error-ledger` runs
- **Then** it exits 1 naming that row and that guard

#### Scenario: An open row outlives its grace window

- **Given** a row with `status: open` observed more than 14 days ago
- **When** `make check-error-ledger` runs
- **Then** it exits 1 naming the row and its age

#### Scenario: The entity page does not carry a row

- **Given** a ledger row whose `id` does not appear in `agent-wiki/entities/error-ledger.md`
- **When** `make check-error-ledger` runs
- **Then** it exits 1 naming the missing row

### Requirement: The ledger is wired into the gates the fleet runs

`make check-error-ledger` SHALL run in `ci-unit` and in `make lane-preflight` (via `FAST_GATES`), and
`make error-ledger-report` SHALL be classified in `scripts/issue_bot_gates.py`.

#### Scenario: A lane pushes without the ledger check

- **Given** a lane whose tree breaks the ledger gate
- **When** `make lane-preflight` runs on it
- **Then** the preflight verdict is `FAILED` and names `check-error-ledger`
