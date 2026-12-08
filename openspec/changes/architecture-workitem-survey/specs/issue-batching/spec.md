## ADDED Requirements

### Requirement: The architecture leg records its scans in one umbrella issue

The architecture bot files a single umbrella issue per refresh backlog and appends one dated row per
scan, each row carrying the scan's own stamp marker.

#### Scenario: A scan with no umbrella yet files one

- **Given** no open issue carries the `architecture-bot-refresh` class marker and the doc has drift
- **When** `make architecture-bot-publish` runs
- **Then** exactly one issue is created, its body carries the class marker and one row carrying `<!-- architecture-bot:<stamp> -->`
- **And** no `gh issue create` call is made

#### Scenario: A later scan appends to the same umbrella

- **Given** an open umbrella already carrying the class marker and a row for an earlier stamp
- **When** a second scan finds drift at a new stamp
- **Then** the second scan's row is appended to that umbrella and no new issue is created
- **And** both stamp markers are on record in the umbrella body

#### Scenario: The umbrella is a closed work item

- **Given** the only issue carrying the class marker is closed
- **When** a scan finds drift
- **Then** a fresh umbrella is opened rather than a closed issue being reopened

#### Scenario: The mirrors describe the scan being published

- **Given** an umbrella whose body already holds rows from earlier scans
- **When** a publish ticks the acceptance criteria of the issue its PR closes
- **Then** the criteria and their proven clauses name the current scan's commit
- **And** the earlier rows remain in the body under the events heading
