# The Hub replay was per-module, so the committed-matrix guard read the live Hub (issue #6514, PR #pending)

## Verified against the spec

`openspec/changes/trend-matrix-snapshot-replay` — capability `trend-list-matrix-network-seam`
(see [[2026-10-30-trend-list-matrix-network-seam]] and
[[2026-10-30-trend-list-matrix-hub-snapshot]]). The requirement changed: the committed-matrix
comparison replays `tests/fixtures/hub-snapshot.json` instead of the Hub of the hour, so it belongs
to the hermetic gate and carries no `network` marker.

## The root cause, not the symptom

Every previous fix re-pinned the fixture. The real defect was in the seam itself.
`scripts/trend_list_matrix.py` does `sys.path.insert(0, REPO/"scripts")` and then
`import model_engine_pick`, while a test imports `scripts.model_engine_pick`. Python keeps those as
**two module objects with two sets of globals**. `hub_snapshot_file` set `_SNAPSHOT_OVERRIDE` on the
test's copy only, so the copy that actually produced the rows fell through to the live Hub. The
guard's own docstring claimed the #1080 replay while running live.

Two consequences, both now pinned by tests:

- the replay is installed in `LLGENIE_HUB_SNAPSHOT` as well as on the module, so every copy of
  `model_engine_pick` in the process replays the recording;
- `_TREE_CACHE` is keyed by `repo@revision|source`, so a recording and the live Hub can no longer
  answer the same repo from one memo entry.

## Measured symptom

`make test-unit-network` (run 47975780266, job 147172934688, head `4369eea34`) failed 20 of 81
cells — every `*/48/*` cell across cuda/rocm/vulkan/metal/cpu — with the single diff
`smallest GGUF is 14 GB` (committed) against `smallest GGUF is 17 GB` (live) for
`Meta Llama 3.1 70B (Q4, MLX)`. The last 10 consecutive `ci-hf-live` runs on main failed the same
way; the committed recording (`tests/fixtures/hub-snapshot.json`) has always said 14.29 GB for
`mmnga/Llama-3.1-70B-Instruct-gguf`, so the fixture and the recording agree — only the live read
disagreed.

## Status

`pytest tests/test_trend_list_matrix.py tests/test_hub_snapshot.py tests/test_check_model_links.py
tests/test_network_marker.py -q` → 119 passed, rc=0 on this branch: the 81 matrix cells now run
hermetically, the routing census has no entry for the file, a mutated recording reddens the guard,
and a guard run with every HTTP request refused still returns the committed rows. Live drift stays
where it belongs: `make check-trend-list-fresh` names the cells and `make trend-staleness-issue`
files the refresh ticket (issue #2901).
