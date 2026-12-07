## Added Requirements

### Requirement: The sweep record is written to a tracker that still accepts comments

The auto-merge sweep SHALL write its record to an issue that GitHub will still accept a comment on,
rotating away from a tracker that has reached the comment cap, and it SHALL NOT fail the lane when the
record cannot be written at all.

#### Scenario: the seed tracker has headroom

- **Given** the seed tracker named by `RECORD` is open and carries fewer than 2500 comments
- **When** the sweep posts its record
- **Then** the record is posted on that seed issue and the sweep exits 0

#### Scenario: the seed tracker is at the cap and another tracker has headroom

- **Given** the seed tracker carries 2500 comments and an open tracker with the same rolling-record
  title carries 12
- **When** the sweep chooses where to write
- **Then** the record is posted on the tracker with headroom, not on the full one

#### Scenario: no tracker has headroom

- **Given** every open rolling-record tracker is at the comment cap
- **When** the sweep chooses where to write
- **Then** a fresh rolling-record tracker issue is filed through `scripts/issue_body.py::render`
  and the record is posted there

#### Scenario: the comment is refused anyway

- **Given** the chosen tracker refuses the comment (`Commenting is disabled on issues with more than
  2500 comments`)
- **When** the sweep finishes its pass
- **Then** the record text is printed to the run log with a `WARN` line, no exception is raised, and
  the sweep's exit code is 0

### Requirement: A deferral is still a green exit

The merge decision and the record are separate: a record that cannot be written changes neither which
PRs are merged nor which are deferred.

#### Scenario: every PR deferred, record unwritable

- **Given** three open PRs each deferred for a red check, and a tracker that refuses comments
- **When** `auto-merge-recheck` runs
- **Then** all three deferrals are reported and the exit code is 0
