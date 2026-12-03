## Tasks

- [x] Measure where a queued producer sits in the repo-wide run list (run 46970136453: absent on
      pages 1-3, present on page 4; present on page 1 of the workflow-scoped list)
- [x] Add `LIST_FALLBACK_PAGES` and a workflow-scoped `gh api` seam in
      `scripts/engine_build_trigger.py`
- [x] Rewrite `_run_verdict`'s 404 fallback to page the engine-build run list, stopping on an empty
      page, and keep the recorded `404` verdict when nothing resolves
- [x] Add tests: a producer only past page 1 resolves; a producer no page resolves keeps the `404`
      verdict; the fallback never exceeds the page bound
- [x] Run the trigger test file and the wiring gate in the CI image (`llgenie/test:latest`)
- [x] Document the fallback in `docs/ARCHITECTURE.md` and record the landing in
      `agent-wiki/2026-12-03-trigger-run-list-pagination.md` + its `docs/changes.d/` fragment
- [x] `make openspec-validate NAME=trigger-run-list-pagination` passes
- [x] `make -s lane-preflight` is green at the pushed head
