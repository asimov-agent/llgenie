# Spec Delta: docs-engine-capabilities-coverage

## ADDED Requirements

### Requirement: a make gate shall name every mapper engine missing from the docs table

The repository SHALL provide a make-reachable gate `check-engine-docs` that enumerates the engines
in `data/engine-capabilities.json` and compares them with the engine ids named in the
"Engine | Servable | Backends" table of `docs/ENGINES.md`. A docs display name SHALL be resolved
through an explicit alias map (a row may name several engines, e.g. the two llama.cpp forks).
The gate SHALL print one finding per mapper engine with no docs row, exit non-zero when any is
missing, and print a clean verdict with the measured counts when none is missing. The comparison
SHALL be a subset (`mapper ⊆ docs`): an engine row that is in the docs but not in the mapper is
extra documentation and SHALL NOT fail the gate.

#### Scenario: a shipped engine has no docs row

- **Given** the mapper contains `edge0` and the docs table has no row resolving to `edge0`
- **When** the `check-engine-docs` gate runs
- **Then** it prints a finding naming `edge0` and exits non-zero
- **And** it does not fail on an engine that is only in the docs table

- **Test:** `tests/test_engine_docs_coverage.py::test_missing_mapper_engine_is_a_finding`

#### Scenario: the two new engines have docs rows

- **Given** the real tree at the fixing head
- **When** the docs table is parsed with the alias map
- **Then** `edge0` and `surogate` resolve to their mapper ids, and the gate's finding set is empty
- **And** their Servable/Backends cells are `yes` (with the pack / cu130 special case) and `cuda`

- **Test:** `tests/test_engine_docs_coverage.py::test_every_mapper_engine_has_a_docs_row`
- **Test:** `tests/test_engine_docs_coverage.py::test_edge0_and_surogate_rows_match_their_skills`

#### Scenario: a clean gate prints measured counts

- **Given** every mapper engine resolves from the docs table
- **When** the gate reports its verdict
- **Then** it prints the mapper count and the docs engine count and exits zero

- **Test:** `tests/test_engine_docs_coverage.py::test_clean_report_counts_mapper_and_docs`

### Requirement: the gate shall be wired into the normal CI unit stage

The new gate SHALL be a `.PHONY` make target in `mk/engines.mk` with a `##` help line, and the
`ci-unit` make sequence SHALL invoke it after `make check-engine-capabilities`, so a new mapper
engine cannot ship docless with all CI gates green. The `##` help line SHALL be named in
`docs/ENGINES.md`, a page linked from `README.md`.

#### Scenario: CI runs the gate

- **Given** the flattened Makefile and the `ci-unit` make sequence
- **When** the wiring is inspected
- **Then** `check-engine-docs` is declared `.PHONY`, is in the sequence after `check-engine-capabilities`,
  and is named in `docs/ENGINES.md`

- **Test:** `tests/test_engine_docs_coverage.py::test_gate_is_phony_wired_into_ci_and_documented`
- **Test:** `tests/test_ci_unit_stage.py::test_the_sequence_is_the_base_recipes_51_commands_byte_for_byte`

### Requirement: the change shall carry a dated note trio

The change SHALL record what was verified in one dated `agent-wiki/` note that cites #3444 and
the PR, one one-row `docs/changes.d/` fragment, and a `CHANGES.md` rendered by `make changes-index`.

#### Scenario: note, fragment and index agree

- **Given** the note and fragment at the fixing head
- **When** `make check-docs` and `make changes-index` run
- **Then** both exit zero and the index contains the new row

- **Test:** `CI job ci-unit -> make check-docs` and local `make changes-index`
