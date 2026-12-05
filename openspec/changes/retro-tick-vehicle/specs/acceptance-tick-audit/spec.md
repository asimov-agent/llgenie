## ADDED Requirements

### Requirement: The tick audit reads the closing vehicle of every ticked criterion

The audit leg SHALL resolve, for every closed issue that carries a ticked criterion, the pull
request(s) whose body closes it, read the check-runs at each such PR's head, keep only the newest
attempt per check name, and record the issue as vehicle-red when any completed check concluded
`failure`, `cancelled` or `timed_out`. An issue whose vehicle cannot be read SHALL be recorded as
unreadable, never as clean.

#### Scenario: a green cited run on a red closing vehicle is still reported

- **Given** a closed issue whose criterion cites a run that concluded `success`
- **And** the PR closing that issue has a completed `linux / lint` check concluding `failure` at its head
- **When** `audit_acceptance_ticks.py vehicle` runs
- **Then** the issue appears in the vehicle-red census with that PR number, head sha and the red check name

#### Scenario: an in-flight check is not a red vehicle

- **Given** a closed issue whose closing PR head has a check whose status is `in_progress` and no completed attempt
- **When** the vehicle leg runs
- **Then** the issue is not counted as vehicle-red

#### Scenario: the newest attempt decides

- **Given** a closing PR head with two attempts of the same check name, the older `failure` and the newer `success`
- **When** the vehicle leg reads that head
- **Then** the check is treated as green and the issue is not vehicle-red

#### Scenario: an unreadable vehicle is reported, not passed

- **Given** a closed issue whose closing PR head cannot be read
- **When** the vehicle leg runs
- **Then** the census names the PR as unreadable instead of omitting the issue

### Requirement: Vehicle-red criteria are annotated append-only, never rewritten

The audit SHALL annotate a vehicle-red issue through the existing `SUPERSEDE-2288` note renderer,
which names the closing PR, its head sha and each red check with its conclusion, and SHALL NOT modify
the issue body or any tick.

#### Scenario: the note carries the vehicle facts

- **Given** a vehicle-red issue with no existing supersession note
- **When** `audit_acceptance_ticks.py notes` renders its note
- **Then** the note starts with the `<!-- SUPERSEDE-2288 -->` marker and contains a `closing vehicle` line naming the PR, the head and the red checks

#### Scenario: posting stays idempotent

- **Given** an issue that already carries a `<!-- SUPERSEDE-2288 -->` comment
- **When** `audit_acceptance_ticks.py post` runs again
- **Then** that issue is skipped and no second note is posted

### Requirement: The vehicle census is reproducible from the Makefile

`make audit-ticks` SHALL include the vehicle census in its printed summary and in the roster JSON it
writes, so the sweep can be re-measured without invoking the script directly.

#### Scenario: the census is printed and stored

- **Given** a repo with at least one vehicle-red closed issue
- **When** `make audit-ticks` is run
- **Then** the summary prints the vehicle-red count and the roster contains the per-issue vehicle record
