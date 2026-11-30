# Tasks: docs-engine-capabilities-coverage (#3444)

- [x] `scripts/check_engine_capabilities.py`: add `check-docs` / `report-docs` commands parsing
      `docs/ENGINES.md` with an explicit docs-name→engine-id alias map; report every mapper engine
      with no docs row; subset check only (mapper ⊆ docs), clean verdict prints both counts.
- [x] `docs/ENGINES.md`: add `edge0` / `surogate` Servable/Backends rows (pack, cu130 notes), remove
      the hard-coded 16-skills count, and document `make check-engine-docs`.
- [x] `mk/engines.mk` + `Makefile`: add `.PHONY` targets `check-engine-docs` / `engine-docs-report`;
      add `make check-engine-docs` to `scripts/ci_unit.py::MAKE_SEQUENCE` after
      `make check-engine-capabilities`; update `tests/test_ci_unit_stage.py` count/insertion.
- [x] `tests/test_engine_docs_coverage.py`: hermetic Given/When/Then tests for missing engine,
      real-tree coverage, row values, subset-not-equality, clean counts and CI wiring.
- [x] Sabotage/restore control: hide one docs row, show the gate RED naming it, restore the original
      bytes (sha256 match), show GREEN — quote command + rc in the change note.
- [x] `make openspec-validate NAME=docs-engine-capabilities-coverage`, `make check-engine-docs`,
      `make check-engine-capabilities`, `make check-docs`, `make check-wiring`, `make test-unit`,
      `make lane-preflight` green at the final head with rc values recorded.
- [x] Note trio (`agent-wiki/2026-11-30-engine-docs-coverage-3444.md`, one `docs/changes.d/` row,
      `make changes-index`), issue START/FINISH bookends, ONE ready-for-review PR closing #3444
      with the adjacent `closes #3444` and a mirrored ticked Acceptance block.
