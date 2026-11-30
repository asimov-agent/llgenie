# engine-install-line-coverage — spec of record

## ADDED Requirements

### Requirement: installer detection is prefix-independent
The engine-pin gate MUST classify a line that invokes pip/uv to install regardless of a
`cd /opt/... &&` or environment-assignment prefix. The detector MUST act on the installer
command in the line, not on a whole-line substring skip that discards prefixed installers.
A genuinely non-install build line (git clone, cmake, ...) carries no installer command and
stays out of the classified surface.

#### Scenario: cd-prefixed editable install is seen
- **Given** a params line that changes directory and then runs `uv pip install -e .` with no exact pin and no declaration
- **When** the gate enumerates the installer surface
- **Then** the line is included and the gate returns non-zero naming the cell and line
- **Test:** `tests/test_engine_pins.py::test_cd_prefixed_unlisted_install_line_reds_the_gate`

#### Scenario: bare unclassified installer still reds
- **Given** the same unclassified installer line without the `cd /opt` prefix
- **When** the gate runs with no declaration covering it
- **Then** it returns non-zero with the same `unclassified engine install line` verdict
- **Test:** `tests/test_engine_pins.py::test_unlisted_install_line_reds_the_gate_with_cell_and_line`

### Requirement: the raw installer surface is a subset of pins and declarations
The gate MUST assert containment against every pip/uv installer line in the committed params,
however prefixed. A regression test MUST enumerate that raw surface independently of the
gate's own `installer_lines()`, so reintroducing a skip filter makes the test red rather than
shrinking the denominator.

#### Scenario: every committed raw installer line is covered
- **Given** the committed `containers/engines/params/*.json` install lines, including the six that were previously dropped by the skip filter
- **When** the raw enumerator is compared with the exact-pin inventory and the declaration set
- **Then** every raw line is contained in their union and the OK line reports `N/N` with N equal to the raw count
- **Test:** `tests/test_engine_pins.py::test_every_raw_install_line_is_classified`

#### Scenario: a new pin or declaration extends coverage without a test edit
- **Given** a fixture tree where one line gains an exact `==` pin and another gains an owned declaration
- **When** the gate asserts coverage
- **Then** containment is green and the reported counts update
- **Test:** `tests/test_engine_pins.py::test_subset_accepts_new_pin_or_declaration`

### Requirement: the six declared lines are owned, not blank-caved
Each previously skipped line MUST appear either as an exact pin in the inventory or as a row
in `containers/engines/pin_exceptions.json` with a non-empty `reason` and `owner`.

#### Scenario: tracked declarations carry reason and owner
- **Given** the tracked declaration file under `containers/engines/`
- **When** the gate loads it and the committed tree is classified
- **Then** every unpinned installer line is declared with a non-empty reason and owner and the file is in git
- **Test:** `tests/test_engine_pins.py::test_declarations_are_tracked_and_name_the_unpinned_lines`
