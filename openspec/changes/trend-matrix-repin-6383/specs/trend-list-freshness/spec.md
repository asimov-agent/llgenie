## MODIFIED Requirements

### Requirement: The committed trend matrix agrees with the live trending on one commit

The repository SHALL keep `tests/fixtures/trend-list-matrix.json` in agreement with the live
Hugging Face trending the pick reads, by re-rendering the fixture set in the prescribed order
(`sync-registry` → `sync-quant-catalog` → `render-trend-list-matrix` → `render-engine-skill-gap` →
`skills-validate`) whenever the staleness read reports a disagreeing cell. The hermetic replay and
the live comparison MUST then agree on the same commit.

#### Scenario: A live quant change is re-pinned

- **Given** the staleness read (`make -s check-trend-list-fresh`) reports cells whose recorded
  `why` string names a GGUF size the live store no longer offers
- **When** the lane runs the prescribed render order on its own tree
- **Then** `make -s check-trend-list-fresh` reports "fresh: the fixture agrees with the live trending
  in all 81 cells"
- **And** `make -s check-trend-list-matrix` exits 0 replaying the recorded Hub answers

#### Scenario: The hermetic gate and the live gate agree

- **Given** the re-rendered fixture and its Hub recordings committed together
- **When** `make test-unit-network` runs `test_trend_list_matches_the_committed_matrix` against the
  live registry
- **Then** every `(arch, vram, ram)` cell passes with no diff
- **And** `make -s check-vram-scope-view` exits 0 against the same registry snapshot
