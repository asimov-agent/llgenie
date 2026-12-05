## ADDED Requirements

### Requirement: The vehicle leg remembers the head it measured

The tick audit SHALL keep a per-head record of the check set it read for a closing PR, keyed by the head sha, and a later run SHALL answer from that record instead of querying GitHub when the head and its closing PR are unchanged and the record is inside the cache TTL.

#### Scenario: A head already measured is not re-fetched

- **GIVEN** a run that measured head `H` for closing PR `P` and wrote the record to the cache file
- **WHEN** a later run finds the same issue closed by the same PR at the same head, and the record is inside the TTL
- **THEN** the census returns the stored check set
- **AND** no `commits/<head>/check-runs` request is made for that head

#### Scenario: A head whose check set changed is re-read

- **GIVEN** a cache record for head `H` whose newest check-run id is `1`
- **WHEN** a later run sees the closing PR rebased to a new head `H2`
- **THEN** `H2` is measured from GitHub and its record is written
- **AND** the census verdict reflects the new head, not the old one

#### Scenario: An expired record is re-measured

- **GIVEN** a cache record whose measurement timestamp is older than the TTL
- **WHEN** the audit runs
- **THEN** the head is read from GitHub again and the record is rewritten

#### Scenario: A failed read is never trusted

- **GIVEN** a head whose check set could not be read
- **WHEN** the census stores the attempt
- **THEN** the record keeps `checks: null`
- **AND** no later run answers from it, so the vehicle is reported unreadable rather than clean

### Requirement: The report states when the census was measured

The audit SHALL print the cache path, its write time, the TTL, and how many heads were reused versus read, and SHALL record the measurement time and method in the roster.

#### Scenario: A stale count is identifiable

- **GIVEN** an audit run that reused cached heads
- **WHEN** the report is printed
- **THEN** the output names the cache file, the UTC write timestamp, the TTL, and the reused/read split
- **AND** the roster carries `measured_at` and `vehicle_cache`
