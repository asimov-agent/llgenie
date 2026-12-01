# Spec Delta: trend-list-freshness

## MODIFIED Requirements

### Requirement: The committed trend matrix shall agree with the live trending

The committed `tests/fixtures/trend-list-matrix.json` SHALL be re-rendered from the live trending
whenever `make -s check-trend-list-fresh` reports a cell disagreement, through the fixed render
order `sync-registry` → `sync-quant-catalog` → `render-trend-list-matrix` →
`render-engine-skill-gap` → `skills-validate`.

#### Scenario: a named drift is re-pinned

- **Given** `make -s check-trend-list-fresh` names stale cells (e.g. `cuda/48/32` and
  `rocm/48/32`, issue #3544)
- **When** the re-pin change lands on `main`
- **Then** `make -s check-trend-list-fresh` exits 0 and `make -s check-trend-list-matrix` exits 0
  against the new fixture+snapshot pair
