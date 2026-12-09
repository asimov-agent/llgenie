## Tasks

- [x] Read the tracker's comment tally through one shape-tolerant helper (`comment_count`) in `scripts/auto_merge.py`.
- [x] Use it in `tracker_comment_count` and in `record_tracker`'s sibling scan so both reads agree.
- [x] Cover the object shape, the bare count, and the closed-tracker case with tests in `tests/test_auto_merge_tracker_comment_shape.py`.
- [x] Cover the cap rotation when the seed tracker's comments arrive as objects, in `tests/test_auto_merge.py`.
- [x] Record the landing as a dated `agent-wiki/` note with its `docs/changes.d/` row and re-render the derived corpus.
- [x] Run `make lint`, `make check-docs`, `make check-wiki-index`, `make check-wiki-graph`, `make check-wiki-schema`, `make check-pr-hygiene`, `make lane-preflight` on this tree.
