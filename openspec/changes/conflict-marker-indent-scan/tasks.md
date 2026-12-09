# Tasks: conflict-marker-indent-scan

- [x] Create the OpenSpec change and its `conflict-marker-gate` requirement with Given/When/Then scenarios
- [x] Widen `MARKER`/`CHEVRON` in `scripts/check_conflict_markers.py` to a stripped-line match at any indentation
- [x] Keep the whole-line requirement so quoted list entries and prose stay content
- [x] Add the tests named in every scenario (2 new tree-side, 1 new diff-side, 4 widened cases) and run them
- [x] Record the one legitimate quoting file in `tests/fixtures/conflict-marker-exceptions.json` with reason, date and issue
- [x] Verify `make check-conflict-markers` exits 0 on the real tree and `make conflict-markers-report` prints the verdict
- [x] Run the lane gates (lint, check-docs, check-wiki-index, check-wiki-graph, check-wiki-schema, check-pr-hygiene, check-issue-bodies, check-wiring, check-workflows, lane-preflight) on the committed head
