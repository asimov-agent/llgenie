# trend-matrix-repin — spec delta

Capability: `trend-list-freshness`
Issue: [#5936](https://github.com/asimov-agent/llgenie/issues/5936)

## ADDED Requirements

### Requirement: the committed trend matrix is re-rendered when the live trending drifts

When `make check-trend-list-fresh` names cells that disagree with the live trending, the
repository SHALL re-render `tests/fixtures/trend-list-matrix.json` and the Hub answers it read into
`tests/fixtures/hub-snapshot.json` from the live registry, in the order
`sync-registry` → `sync-quant-catalog` → `render-trend-list-matrix` → `render-engine-skill-gap` →
`skills-validate`, and land the delta as its own change.

WHEN the live trending selects a different model for a cell than the committed fixture records,
THEN the fixture pair is re-rendered and both gates report the same answer on the same commit.

#### Scenario: drift is re-rendered, not forgiven
Given a committed matrix whose cells no longer match the live trending,
When   the lane runs `make -s render-trend-list-matrix` after `sync-registry` and `sync-quant-catalog`,
Then   `make -s check-trend-list-matrix` and `make -s check-trend-list-fresh` both exit 0 at that head.
- **Test:** `CI job ci-hf-live -> make trend-freshness-gate`; hermetic half `tests/test_trend_list_matrix.py::test_staleness_cells_are_empty_when_the_two_matrices_agree`

#### Scenario: the refreshed pair agrees with itself
Given the re-rendered fixture pair,
When   `make -s check-trend-list-matrix` replays `tests/fixtures/hub-snapshot.json`,
Then   every recorded Hub answer is in the snapshot and the matrix is reproduced cell by cell.
- **Test:** `tests/test_trend_list_matrix.py::test_trend_list_matches_the_committed_matrix`

#### Scenario: the drift fingerprint moves to the refreshed value
Given the re-render landed on `main`,
When   `make -s post-merge-live-check` reads the trend fingerprint,
Then   the fingerprint equals the fingerprint of the committed fixture and the check exits 0.
- **Test:** host landing read `make -s post-merge-live-check`; hermetic half `tests/test_post_merge_live_check.py::test_landing_with_both_batteries_green_and_matching_fingerprint_exits_zero`
