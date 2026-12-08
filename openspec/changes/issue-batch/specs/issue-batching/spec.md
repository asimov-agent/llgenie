## ADDED Requirements

### Requirement: A reporting leg records a stream of same-kind events in one umbrella issue

A leg that scans and finds N occurrences of one condition SHALL file one issue carrying one dated row
per event, and SHALL keep each event's own marker inside the umbrella body so its dedupe read still
works.

#### Scenario: The first scan opens the umbrella

Given a leg that has never filed for this condition
When it records the events it found
Then exactly one issue is created, and its body carries the umbrella marker plus one row per event,
each row ending with that event's own marker

#### Scenario: A later scan adds only the events it has not already recorded

Given an umbrella already carrying rows for some events
When the leg runs again with new and previously-seen events
Then no second issue is created, and only the new markers appear in the umbrella body

#### Scenario: A closed umbrella still remembers its events

Given the umbrella issue has been closed
When the leg dedupes
Then the search reads closed issues too, so an event already on record is not re-filed

#### Scenario: A refused write is reported, not swallowed

Given the umbrella write fails
When the leg reports its verdict
Then the failure reason is returned so the caller's exit code stays honest

### Requirement: Issue producers are surveyed for the cardinality of their dedupe key

Every producer registered in `scripts/issue_body.py::PRODUCERS` SHALL be measured: a key that changes
every scan (run id, `generated_utc`, date stamp, head sha) is per-scan and is a storm; a key naming a
class is per-class.

#### Scenario: The report prints the census and never fails

Given the registered producers
When `make issue-producer-survey-report` runs
Then every producer is printed with its measured shape and the exit code is 0

#### Scenario: A new per-scan producer is a finding

Given a producer whose marker is keyed on a per-scan value, not baselined, and not routing through the
umbrella
When `make check-issue-producer-survey` runs
Then the gate exits non-zero naming that producer

#### Scenario: Grandfathered debt is recorded with the issue that pays it off

Given the producers that predate this rule
When the baseline is read
Then each entry names an issue, and a producer that has moved to the umbrella while still in the
baseline is reported as stale
