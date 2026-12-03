# conflict-marker-gate

## ADDED Requirements

### Requirement: `mk/bots.mk` carries no conflict marker

The `verify-closure:` target header and its recipe MUST sit together in `mk/bots.mk` with no
conflict-marker line between them; the stray `>>>>>>> 1c88475ea (feat(bots): wire the verdict claim
cycle to make targets)` line measured at `main` head `eb88b5ec7c9f82f1a9e76de081972925f5717b42` MUST
be deleted.

WHEN the tracked contents of `mk/bots.mk` are scanned for a line that is exactly a git conflict
marker
THEN no such line exists, and the target's two recipe lines follow its header directly.

#### Scenario: the shipped mk/bots.mk is clean

- **Given** the repository tree after this change
- **When** every tracked file is scanned for a column-0 conflict marker
- **Then** `mk/bots.mk` is not a finding
- **Test:** `tests/test_check_conflict_markers.py::test_the_shipped_tree_has_no_marker`

### Requirement: the gate flags a tracked file that carries a conflict marker

`scripts/check_conflict_markers.py` MUST scan every file git tracks and report each file that
contains a line consisting exactly of `<<<<<<<`, `=======` or `>>>>>>>` (with an optional trailing
label) at column 0, when the file also carries a `<<<<<<<` or `>>>>>>>` line. A file whose only
marker-shaped line is a bare `=======` MUST NOT be a finding, and a marker that is indented MUST NOT
be a finding. Findings MUST be reported as `path: conflict marker on line(s) N` — path and line
numbers only, never file content.

WHEN a tree contains a Makefile line `>>>>>>> 1c88475ea (...)`
THEN `check` exits non-zero and names that file and line number

#### Scenario: a marker wedged between a target header and its recipe is caught

- **Given** a tree whose `mk/bots.mk` has the marker on line 2
- **When** `scripts/check_conflict_markers.py check` runs over it
- **Then** it exits 1 and its output names `mk/bots.mk` and `line(s) 2`
- **Test:** `tests/test_check_conflict_markers.py::test_the_marker_that_reached_main_is_a_finding`

#### Scenario: a setext heading is not read as a conflict

- **Given** a markdown file whose only marker-shaped line is a bare `=======` under a heading
- **When** the gate runs
- **Then** it exits 0, because a real conflict brings a chevron
- **Test:** `tests/test_check_conflict_markers.py::test_a_setext_heading_is_not_a_conflict`

#### Scenario: an indented marker is content, not an unresolved merge

- **Given** a test file that holds `'<<<<<<< HEAD'` inside an indented list literal
- **When** the gate runs
- **Then** it exits 0, because the marker is not at column 0
- **Test:** `tests/test_check_conflict_markers.py::test_an_indented_marker_is_content_not_a_finding`

### Requirement: an exemption is dated and self-invalidating

A file may be exempted only by an entry in `tests/fixtures/conflict-marker-exceptions.json` carrying
a reason, a date and the issue that recorded it. An entry whose file is no longer tracked, or no
longer carries a marker, MUST fail the gate as stale.

WHEN the allowlist names a file that no longer contains a marker
THEN `check` exits non-zero and reports the exception as stale

#### Scenario: a recorded exception honours its file

- **Given** a fixture file that carries a marker and an allowlist entry naming it
- **When** the gate runs
- **Then** it exits 0
- **Test:** `tests/test_check_conflict_markers.py::test_a_dated_exception_exempts_its_file`

#### Scenario: a stale exception is a failure

- **Given** an allowlist entry naming a file that no longer carries a marker
- **When** the gate runs
- **Then** it exits 1 and names the entry as stale
- **Test:** `tests/test_check_conflict_markers.py::test_a_stale_exception_fails`

### Requirement: the gate is wired into the unit lane and classified for the issue bot

`make check-conflict-markers` and `make conflict-markers-report` MUST exist in `mk/gates.mk` with a
`##` help line and a `.PHONY:` declaration; `make check-conflict-markers` MUST appear in
`scripts/ci_unit.py`'s `MAKE_SEQUENCE` directly after `make check-file-hygiene`; and
`scripts/issue_bot_gates.py` MUST classify `check-conflict-markers` in `DEFERRED` with a rationale.

WHEN the `ci-unit` sequence is enumerated
THEN `make check-conflict-markers` is one of its steps, in position after `make check-file-hygiene`

#### Scenario: ci-unit runs the gate

- **Given** `scripts/ci_unit.py`'s `MAKE_SEQUENCE`
- **When** it is enumerated
- **Then** it contains `make check-conflict-markers` immediately after `make check-file-hygiene`
- **Test:** `tests/test_check_conflict_markers.py::test_the_gate_runs_in_ci_unit`

#### Scenario: the gate is documented as a user-facing target

- **Given** `mk/gates.mk`
- **When** `make help`-style target extraction lists every user-facing target
- **Then** `check-conflict-markers` and `conflict-markers-report` appear with help lines and `.PHONY:`
  declarations, and both are documented in README/docs
- **Test:** `make check-docs` (gate), `make check-wiring` (gate)
