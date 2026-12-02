# Spec delta: trend-list-freshness

## ADDED Requirements

### Requirement: the committed trend matrix is re-pinned when the live battery names drift

When `ci-hf-live` reports a cell in which the committed
`tests/fixtures/trend-list-matrix.json` disagrees with the live trending build,
the drift MUST be answered by re-rendering the committed fixtures through the
fixed order `sync-registry` -> `sync-quant-catalog` -> `render-trend-list-matrix`
-> `render-engine-skill-gap` -> `skills-validate`, and the re-pin MUST land as its
own issue-tracked change. Hand-editing a single `why` string in the fixture is not
an acceptable re-pin.

#### Scenario: the DeepSeek-V4-Flash cells

- **Given** the committed matrix pins DeepSeek-V4-Flash at "smallest GGUF is 77 GB"
  for the `cuda/48/32` and `rocm/48/32` cells
- **When** the live trending build reports 57 GB for the same cells
- **Then** the re-rendered fixture carries the live number and the hermetic and live
  matrix checks both pass

#### Scenario: the re-pin is provable without the live network

- **Given** the re-rendered fixtures and their recorded Hub answers
- **When** `make check-trend-list-matrix` replays `tests/fixtures/hub-snapshot.json`
- **Then** the committed matrix equals `matrix()` on the vendored registry, and the
  fingerprint line names the registry stamp the matrix was rendered for

### Requirement: a re-pin re-renders every fixture derived from the registry stamp

A re-pin that moves the vendored registry stamp MUST also re-render the fixtures
derived from it, including `tests/fixtures/vram-scope-view.json`, so no gate in
`ci-unit` reddens on a fixture left behind by the same refresh.

#### Scenario: the VRAM scope view follows the stamp

- **Given** `check-vram-scope-view` compares the fixture's `generated_utc` with the
  vendored registry's stamp
- **When** the re-pin moves the stamp to `2026-11-27T21:39:02Z`
- **Then** `make -s render-vram-scope-view` has been run and
  `make -s check-vram-scope-view` exits 0 on the committed fixture
