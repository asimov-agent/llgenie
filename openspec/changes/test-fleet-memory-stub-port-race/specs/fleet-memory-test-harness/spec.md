# fleet-memory-test-harness — spec of record

## ADDED Requirements

### Requirement: a bound port is published atomically
The stub MUST publish its bound port through a rename so the sentinel file is never observable in an empty state.

#### Scenario: the sentinel never exists without a port
- **Given** a stub that binds an ephemeral port
- **When** it publishes the port through its sentinel file
- **Then** any reader that observes the file reads a complete, parseable port value
- **Test:** `tests/test_fleet_memory_gate.py::test_stub_publishes_port_atomically`

### Requirement: the reader waits for a parseable port
The reader MUST treat an existing-but-empty sentinel as "not yet reported" and keep polling until the deadline or a non-empty value appears.

#### Scenario: empty-then-filled sentinel is read correctly
- **Given** a sentinel file that exists but is empty, filled by a real child process a moment later
- **When** the reader waits for the port
- **Then** it returns the filled value instead of raising `ValueError`
- **Test:** `tests/test_fleet_memory_gate.py::test_wait_for_port_ignores_empty_file`

#### Scenario: a stub that dies without reporting fails loudly
- **Given** a stub process that exits before writing a port
- **When** the reader waits for the port
- **Then** it raises `RuntimeError` naming the missing report
- **Test:** `tests/test_fleet_memory_gate.py::test_wait_for_port_dead_stub_fails_loudly`
