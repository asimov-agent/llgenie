# Tasks: trend-matrix-snapshot-replay

- [x] Replay `tests/fixtures/hub-snapshot.json` inside `test_trend_list_matches_the_committed_matrix` and drop its `network` marker.
- [x] Remove the file's entry from the pinned `EXPECTED_NETWORK_TESTS` census in `tests/test_check_model_links.py`.
- [x] Add hermetic tests: the replay is identical on two runs, and a changed Hub answer in the recording reddens the comparison.
- [x] Prove the guard: `pytest tests/test_trend_list_matrix.py tests/test_check_model_links.py -q` exits 0 with no deselected matrix cell.
- [x] Prove the seam still guards: `make -s check-trend-list-matrix` exits 0 and `make -s check-trend-list-fresh` still reports the live drift as a report, not a test failure.
- [x] Run the pre-push gates: `make lane-preflight` exits 0 on the clean tree.
- [x] Write the dated `agent-wiki/` record and its `docs/changes.d/` fragment, and confirm `make -s check-docs` exits 0.
