## ADDED Requirements

### Requirement: The Strata model map is resolved, never assumed at the checkout root

The syncing script SHALL locate Strata's `setup.py` at the checkout root when present, otherwise at
`terminal/setup.py`, and SHALL import it with the directory holding that file on `sys.path`. When
neither path exists, the script SHALL fail with a message naming both paths it tried. Both layouts
SHALL yield the same generated map shape and provenance.

#### Scenario: Upstream moves the map under terminal/

- **WHEN** a Strata checkout has `terminal/setup.py` and no root `setup.py`, and that setup.py
  imports a sibling package from `terminal/`
- **THEN** `sync`, `check-live` and `check --src` extract the map from `terminal/setup.py` and resolve
  the sibling import from `terminal/`, with no `FileNotFoundError` and no foreign module reuse

#### Scenario: The old root layout still works

- **WHEN** a Strata checkout has a root `setup.py` (the committed v0.2.15 pin)
- **THEN** the script reads that file exactly as before and the committed map/vendor compare green

### Requirement: The vendor records the source it actually read

`sync` SHALL vendor the resolved setup.py (flattened to the vendor's canonical `setup.py`) and SHALL
record its checkout-relative path in the vendor manifest. Import-surface discovery for the vendored
copy SHALL search the directory holding the resolved source, so a setup.py under `terminal/` vendors
its `strata_control` siblings. The hermetic `check` SHALL continue to accept the committed
manifest/pair and compare the same canonical map text.

#### Scenario: A terminal/ setup is vendored

- **WHEN** `sync` reads `terminal/setup.py` from a checkout
- **THEN** the manifest records `source_path: terminal/setup.py`, the vendored setup.py hashes to
  its manifest sha256, and `check --vendor` is green with the map that sync wrote

#### Scenario: An existing root-layout vendor still checks

- **WHEN** `check` reads the committed vendor whose manifest has no `source_path`
- **THEN** the check stays green and names no new required manifest key
