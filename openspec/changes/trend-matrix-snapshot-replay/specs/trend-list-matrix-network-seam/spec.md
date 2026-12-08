# Spec Delta: trend-matrix-snapshot-replay

## MODIFIED Requirements

### Requirement: The committed-matrix comparison runs only on the network seam

`tests/test_trend_list_matrix.py::test_trend_list_matches_the_committed_matrix` SHALL replay the
recorded Hub answers in `tests/fixtures/hub-snapshot.json` (the #1080 seam,
`scripts/model_engine_pick.hub_snapshot_file`) for every `matrix()` call it makes, so the comparison
is against the recording the fixture was rendered from and not the Hub of the hour. It SHALL NOT
carry the `network` marker: with the replay it reaches no network, so the hermetic unit gate
(`make test-unit`) SHALL own all 81 of its parameterised nodes and the network seam SHALL collect
none of them. Live Hub drift SHALL be reported by the staleness lane (`make check-trend-list-fresh`,
`make trend-staleness-issue`), never by a failing unit node.

WHEN the hermetic gate's selection is computed
THEN every node of `test_trend_list_matches_the_committed_matrix` SHALL be collected, and the
network seam SHALL collect none of them.

#### Scenario: the guard passes with no route to the Hub

Given the committed `tests/fixtures/trend-list-matrix.json` and its matching
`tests/fixtures/hub-snapshot.json`
When  `test_trend_list_matches_the_committed_matrix` runs under `-m "not network"`
Then  the rows `matrix()` returns equal the committed rows for all 81 `(arch, vram, ram)` cases.

- **Test:** `tests/test_trend_list_matrix.py::test_trend_list_matches_the_committed_matrix`

#### Scenario: the recording answers every cell of the guard

Given the 81 cases of `tlm.CASES`
When  each cell replays `tests/fixtures/hub-snapshot.json` with no route
Then  a URL the recording does not carry raises `HubSnapshotMissing` and reds that cell — the
  guard can never silently fall back to the live tree.

- **Test:** `tests/test_trend_list_matrix.py::test_trend_list_matches_the_committed_matrix`
  (all 81 nodes) and `tests/test_hub_snapshot.py::test_a_gap_in_the_recording_raises`

#### Scenario: the replay is the same answer twice

Given one cell of the guard
When  it is replayed twice from the same recording
Then  the two row lists are identical and equal to the committed fixture.

- **Test:** `tests/test_trend_list_matrix.py::test_the_guard_is_deterministic_across_two_replays`

#### Scenario: the replay reaches every copy of the module

Given `scripts/trend_list_matrix.py` imports `model_engine_pick` off the scripts path while the
test imports `scripts.model_engine_pick` — two module objects, two globals
When  `hub_snapshot_file(path)` is entered and the guard's own copy reads a recorded URL
Then  that copy replays the recording (via `LLGENIE_HUB_SNAPSHOT`), and a tree cached under one
  source is never served to another.

- **Test:** `tests/test_hub_snapshot.py::test_the_replay_reaches_every_copy_of_the_module`

#### Scenario: a changed answer in the recording reddens the guard

Given a copy of the recording in which every recorded repo tree has its GGUF sizes doubled
When  the committed-matrix comparison replays that recording
Then  at least one case's rows differ from the committed fixture, proving the replay feeds the
  comparison.

- **Test:** `tests/test_trend_list_matrix.py::test_a_changed_hub_answer_in_the_recording_reddens_the_guard`

#### Scenario: the routing census is updated, not violated

Given the marker removed from the comparison and `EXPECTED_NETWORK_TESTS` updated in the same change
When  `tests/test_check_model_links.py::test_the_network_membership_of_the_hf_data_path_files_is_exact`
      runs
Then  the marks found equal the expected map, with `test_trend_list_matrix.py` mark-free.

- **Test:** `tests/test_check_model_links.py::test_the_network_membership_of_the_hf_data_path_files_is_exact`
