## ADDED Requirements

### Requirement: The vehicle head cache is durable across lanes

The audit legs SHALL keep the vehicle head cache in a repo-keyed path outside the lane's
working directory, so a lane that starts cold reads the heads an earlier lane measured.

#### Scenario: A cold lane reads what an earlier lane wrote

Given a cache written by one lane into the durable repo-keyed path,
When a second lane runs `audit` from a different working directory with no `--vehicle-cache` flag,
Then the heads are answered from that file without reading GitHub.

- **AND** the second lane's report says the records were reused
- **Test:** `tests/test_audit_acceptance_ticks.py::test_a_cold_lane_reuses_the_durable_cache_an_earlier_lane_wrote`

#### Scenario: The cache path is outside the repository tree

Given the default cache path,
When it is resolved for any repo,
Then it lies outside the repository working tree and is never a tracked file.

- **AND** the lane's `audit-out/` directory stays gitignored
- **Test:** `tests/test_audit_acceptance_ticks.py::test_the_default_cache_path_is_outside_the_repo_tree`

### Requirement: The default cache TTL is 72 hours

A cached head record SHALL be reusable for 72 hours by default, and a record older than the
effective TTL SHALL be re-measured.

#### Scenario: A record from the previous sweep is still usable

Given a head record written 71 hours ago,
When the audit runs with the default TTL,
Then that head is answered from the cache.

- **Test:** `tests/test_audit_acceptance_ticks.py::test_a_record_younger_than_the_default_ttl_is_reused`

#### Scenario: A record older than the TTL is re-measured

Given a head record written 73 hours ago,
When the audit runs with the default TTL,
Then the head is read from GitHub again.

- **Test:** `tests/test_audit_acceptance_ticks.py::test_a_record_older_than_the_ttl_is_measured_again`

#### Scenario: The report shows the age of the records it reused

Given a cache written at a known time,
When the audit prints its vehicle census,
Then the report names the write time of the cache it read and the age of the oldest reused record.

- **Test:** `tests/test_audit_acceptance_ticks.py::test_a_cold_lane_reads_the_cache_an_earlier_lane_wrote`
