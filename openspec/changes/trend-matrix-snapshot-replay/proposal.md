# Proposal: trend-matrix-snapshot-replay

## Why

`tests/test_trend_list_matrix.py::test_trend_list_matches_the_committed_matrix` compares the
committed trend matrix against `matrix()` while `matrix()` reads the LIVE Hugging Face tree for
every model no engine can run (`_no_fit_reason -> gguf_weights -> _tree`). The expected rows are a
pinned fixture, so the test fails whenever the Hub re-quantises a model.

Measured on `origin/main` `4369eea34132753d257faed7ebd0ac345b8ce4e4`: 20 of the 81 committed cells
fail — every cell with VRAM 48 GB across cuda/rocm/vulkan/metal/cpu and RAM 8/32/60/64 — each with
the single diff `smallest GGUF is 14 GB` (fixture) against `smallest GGUF is 17 GB` (live) for
`Meta Llama 3.1 70B (Q4, MLX)`. The same 20 cells failed the last 10 consecutive `ci-hf-live` runs
on main (47820318714 … 47975780266), 20 failed / 13612 passed each time. The hermetic seam already
exists — `scripts/model_engine_pick.hub_snapshot_file()` replaying
`tests/fixtures/hub-snapshot.json` (issue #1080), used by `make check-trend-list-matrix` — and it
reproduces the fixture exactly: replaying the recorded answers yields 0 disagreeing cells. GitHub
issue: #6514.

## What Changes

- The committed-matrix test replays the recorded Hub answers, so the comparison is against the
  recording the fixture was rendered from, not the Hub of the hour.
- It loses the `network` marker: with the replay it reaches no network, so it runs in the hermetic
  unit gate instead of being deselected from it.
- **The root cause is fixed in the seam, not in the test.** `hub_snapshot_file` installs the
  recording in `LLGENIE_HUB_SNAPSHOT` for the whole process as well as on its own module object,
  because `scripts/trend_list_matrix.py`'s top-level `import model_engine_pick` and a test's
  `from scripts import model_engine_pick` are two module objects with two globals — the per-module
  override never reached the copy that produced the rows.
- `_TREE_CACHE` is keyed by `repo@revision|Hub source`, so a memo populated by one source can never
  answer a call made under another.
- The routing census in `tests/test_check_model_links.py` (`EXPECTED_NETWORK_TESTS`) drops the
  entry, because a mark-free data-path file must not be in the pinned network set.
- New tests prove the seam: the replay reaches the twin module copy, two replays of one recording
  are identical, a recording whose tree sizes changed reddens the comparison, and the guard still
  returns the committed rows with every HTTP request refused.
- Live drift keeps its home: `make check-trend-list-fresh` names the disagreeing cells and
  `make trend-staleness-issue` files the refresh ticket. A Hub change becomes work, never a red
  battery.

## Impact

- Affected specs: `trend-matrix-guard` (new requirement: the guard is deterministic).
- Affected code: `tests/test_trend_list_matrix.py`, `tests/test_check_model_links.py`.
- Affected GitHub state: `make test-unit-network` stops reddening on main; issue #6514 closes with
  the PR.
- Not covered: re-pinning the 20 drifted fixture rows against the current live trending stays with
  issue #6383 and pull request #6386.
