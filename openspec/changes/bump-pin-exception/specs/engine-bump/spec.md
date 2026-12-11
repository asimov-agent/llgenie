## ADDED Requirements

### Requirement: A bump keeps the pin-exception record of a release-URL wheel in step

WHEN a bump changes a release-URL wheel line in an engine's params THEN the bump SHALL update the
matching `containers/engines/pin_exceptions.json` record in the same commit, preserving its owner
and reason, and SHALL write a standard record when none exists.

#### Scenario: a moved URL rewrites its record

- **Given** params that moved from one release URL to another and a record naming the old URL
- **When** the bump declares the release-URL wheels
- **Then** the record names the new URL and keeps its owner and reason
- **Test:** `tests/test_engine_pins_declare.py::test_a_moved_url_rewrites_the_record_and_keeps_owner_and_reason`

#### Scenario: an undeclared URL gets a record

- **Given** params carrying a release-URL wheel and no record
- **When** the bump declares it
- **Then** a record exists with the standard reason and the owning image
- **Test:** `tests/test_engine_pins_declare.py::test_a_new_url_line_with_no_record_gets_one`

#### Scenario: nothing to change changes nothing

- **Given** a declared tree, or the committed tree
- **When** the step runs again
- **Then** no byte of the declaration file changes
- **Test:** `tests/test_engine_pins_declare.py::test_a_second_run_changes_nothing`
