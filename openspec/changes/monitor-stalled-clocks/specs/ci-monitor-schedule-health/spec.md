## Added Requirements

### Requirement: Every schedule-carrying workflow lane is expected to run

The CI monitor (`scripts/ci_monitor.py`, `make ci-monitor`) MUST discover every workflow file under `.github/workflows/` that carries an `on: schedule:` cron and derive its expected run interval from that cron (a day-of-week-restricted cron is weekly, an `*/N` hour field is N hours, an `*/N` minute field is N minutes, a fixed clock with no day restriction is daily).

#### Scenario: A lane with a two-hour clock gets a two-hour interval
- **Given** `.github/workflows/zero-job-pending.yml` contains `- cron: "11 */2 * * *"`
- **When** the monitor collects scheduled lanes
- **Then** the lane is tracked with a 2 h interval and a grace of `2 * 2 h = 4 h` (never below the 3 h minimum)

#### Scenario: A workflow without a schedule is not tracked
- **Given** a workflow file with no `schedule:` block
- **When** the monitor collects scheduled lanes
- **Then** the file produces no lane and can never produce a CLOCK-STALL line

### Requirement: A lane whose newest completed run is stale is a CLOCK-STALL incident

The monitor MUST emit `CLOCK-STALL workflow=<file> cron=<expr> last_run=<databaseId>` for every tracked lane whose newest completed run (any trigger event) is older than twice its cron interval, minimum 3 h of grace, and `last_run=none` when the lane has no completed run at all.

#### Scenario: A clock that stopped firing is named
- **Given** a tracked lane with cron `11 */2 * * *` whose newest completed run ended 19 days ago
- **When** the snapshot is built
- **Then** the snapshot contains `CLOCK-STALL workflow=zero-job-pending.yml cron=11 */2 * * * last_run=43701802231`

#### Scenario: A clock that ran inside its grace is not an incident
- **Given** a tracked lane with cron `11 */2 * * *` whose newest completed run finished 1 h ago
- **When** the snapshot is built
- **Then** no CLOCK-STALL line is emitted for that lane

#### Scenario: A lane that has never run is a stall too
- **Given** a tracked lane with no runs at all
- **When** the snapshot is built
- **Then** the snapshot contains `CLOCK-STALL workflow=<file> cron=<expr> last_run=none`

### Requirement: CLOCK-STALL lines keep the snapshot byte-stable

A CLOCK-STALL line MUST carry no timestamps or age values: the same incident set renders to the same bytes on every tick, so the monitor cron's hash-gate suppresses unchanged output (issue #3013).

#### Scenario: Two ticks with the same stall report the same bytes
- **Given** a stalled lane and two `now` values six hours apart
- **When** the snapshot is built with each `now`
- **Then** both snapshots are byte-identical

### Requirement: Triage never routes a CLOCK-STALL

`--triage` MUST NOT hand a CLOCK-STALL incident to the run-failure reactor (there is no failed run to explain); it prints the snapshot containing the CLOCK-STALL lines and routes only MAIN-RED and PR-CHECKS incidents as before.

#### Scenario: A stall-only snapshot routes nothing
- **Given** a board with no red main run, no failing PR checks, and one stalled clock
- **When** `--triage --dry` runs
- **Then** the snapshot names the CLOCK-STALL and no TRIAGE-MAIN or TRIAGE-PR verdict line appears
