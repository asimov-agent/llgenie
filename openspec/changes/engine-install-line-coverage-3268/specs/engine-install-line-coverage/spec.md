## ADDED Requirements

### Requirement: every pip/uv installer line is inventoried or explicitly declared
The engine-pin gate SHALL classify every pip/uv install line in
`containers/engines/params/*.json` (after the existing `_EBUILD_SKIP` /
`_INSTALLER` filters) into (a) an exact `==` pin in the inventory or (b) a
declaration in a git-tracked file under `containers/engines/` naming the params
file, variant, exact line, reason and owning image. The assertion SHALL be a
subset (`installer_lines ⊆ inventoried_pins ∪ declared_exceptions`), never list
equality, so adding a legitimate pin or exception does not require editing a test.

#### Scenario: the committed tree is fully classified
- **WHEN** `engine_pins.check()` runs against the committed params tree at the fixing head
- **THEN** all 21 installer lines are classified (6 exact pins + 15 declarations) and
  the gate prints the inventory count together with the classified/total line count
- **Test:** `tests/test_engine_pins.py::test_every_committed_install_line_is_classified`

#### Scenario: an unlisted install line reddens the gate
- **WHEN** a params cell gains one pip/uv install line that is neither an exact pin
  nor a declaration
- **THEN** `check()` exits 1 and names that line's params file and variant
- **Test:** `tests/test_engine_pins.py::test_unlisted_install_line_reds_the_gate_with_cell_and_line`

#### Scenario: removing an exact pin reddens the gate
- **WHEN** an exact `==` pin is removed from a params cell's install line and no
  declaration covers the resulting unpinned line
- **THEN** `check()` exits 1 and names that cell and line; the pre-fix tree's
  6/21 green can no longer silently shrink
- **Test:** `tests/test_engine_pins.py::test_removing_an_exact_pin_reds_the_gate`

#### Scenario: adding a pin or a declaration needs no test edit
- **WHEN** a new exact pin or a new valid declaration appears in a fixture tree
- **THEN** the subset assertion accepts it and `check()` stays green — the gate
  checks containment, not roster equality
- **Test:** `tests/test_engine_pins.py::test_subset_accepts_new_pin_or_declaration`

### Requirement: the SBOM assertion and policy are unchanged
The gate SHALL keep the one-way `inventoried pins ⊆ SBOM components` assertion and
SHALL NOT weaken `data/security-policy.json`, scanner digests, allowlists, rule
packs, `fail_on`, `require_fix` or severity sets.

#### Scenario: a declared exception is visible as out of SBOM scope
- **WHEN** the declaration file is read at the fixing head
- **THEN** it records `setuptools`, `wheel` and `setuptools-scm` install lines with
  their owning images, and the SBOM assertion still fails on any inventoried pin
  missing from `sbom.cdx.json`
- **Test:** `tests/test_engine_pins.py::test_declarations_are_tracked_and_name_the_unpinned_lines`
