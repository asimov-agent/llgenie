# Tasks

- [x] 1. `openspec/changes/bots-mk-conflict-marker` — proposal + `specs/conflict-marker-gate/spec.md` (G/W/T, a `- **Test:**` line per scenario) + this checklist
- [x] 2. `mk/bots.mk` — delete the stray `>>>>>>> 1c88475ea (...)` line between the `verify-closure:` header and its recipe
- [x] 3. `scripts/check_conflict_markers.py` — scan `git ls-files`, flag column-0 `<<<<<<<`/`=======`/`>>>>>>>` lines when a chevron is present, honour a dated exception fixture, fail a stale exception, report paths + line numbers only
- [x] 4. `tests/fixtures/conflict-marker-exceptions.json` — dated allowlist fixture (starts empty)
- [x] 5. `mk/gates.mk` — `check-conflict-markers` + `conflict-markers-report` targets (`##` help, declared `.PHONY:`)
- [x] 6. `scripts/ci_unit.py` — `make check-conflict-markers` in `MAKE_SEQUENCE` after `make check-file-hygiene`, with the issue-number comment in the additions note
- [x] 7. `scripts/issue_bot_gates.py` — `check-conflict-markers` classified in `DEFERRED` with its rationale
- [x] 8. `tests/test_check_conflict_markers.py` — a test per spec scenario, plus the real-tree pass and the ci-unit wiring assertion
- [x] 9. `README.md` + `docs/ARCHITECTURE.md` — document both targets next to the other gates
- [x] 10. `agent-wiki/2026-12-03-bots-mk-conflict-marker.md` + `docs/changes.d/2026-12-03-bots-mk-conflict-marker.md` — the work record and its index row (issue #5040)
- [x] 11. Verified: `make -s check-conflict-markers`, `make -s lint`, `make -s check-wiring`, `make -s check-docs`, `make openspec-validate NAME=bots-mk-conflict-marker` all exit 0 and `tests/test_check_conflict_markers.py` passes in the docker test image
