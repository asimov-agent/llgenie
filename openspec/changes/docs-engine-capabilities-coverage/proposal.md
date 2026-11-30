# Proposal: docs-engine-capabilities-coverage

## Why

At canonical `origin/main=b8780ff17141dad8edc54a399ad1e833801ca7d8` the human-facing
"Engine | Servable | Backends" table in `docs/ENGINES.md` names 16 of the 18 engines in
`data/engine-capabilities.json`. `edge0` (skill `servable: true`, `backends: [cuda]`,
`formats: [pack]`) and `surogate` (`servable: true`, `backends: [cuda]`,
`formats: [gguf, safetensors]`) ship CUDA images and are printed by `make engine-list`,
but have no docs row. The same command block still claims `make engine-list # all 16 skills`.
`make check-engine-capabilities` checks skills and params as subsets of the mapper; nothing
checks the reverse direction `mapper ⊆ docs`, so a new engine can ship with green gates and
no user-visible entry. Issue: #3444.

## What Changes

- `docs/ENGINES.md`: add the `edge0` and `surogate` rows (Servable/Backends from their
  skills and the mapper, with the pack and cu130 special cases named in the table),
  remove the hard-coded skill count, and document the new gate command.
- `scripts/check_engine_capabilities.py`: add a `check-docs` / `report-docs` surface that
  parses the table with an explicit docs-name→engine-id alias map and reports every
  mapper engine with no docs row. The check is a subset (`mapper ⊆ docs`), never an
  equality; extra docs rows are fine.
- `mk/engines.mk` + `Makefile`: add the `.PHONY` make targets `check-engine-docs` and
  `engine-docs-report`. Wire `check-engine-docs` into `scripts/ci_unit.py::MAKE_SEQUENCE`
  (the `ci-unit` stage) so the gate runs in normal CI.
- `tests/test_engine_docs_coverage.py`, `tests/test_ci_unit_stage.py`: hermetic tests for
  the subset verdict, the docs alias map, the two new rows' values, and the CI wiring.
- `agent-wiki/`, `docs/changes.d/`, `CHANGES.md`: the note trio via `make changes-index`.

## Impact

- Affected specs: `docs-engine-capabilities-coverage` (new capability).
- Affected code: `docs/ENGINES.md`, `scripts/check_engine_capabilities.py`, `mk/engines.mk`,
  `Makefile`, `scripts/ci_unit.py`, `tests/test_ci_unit_stage.py`,
  `tests/test_engine_docs_coverage.py`, note trio.
- Affected gates: `check-engine-docs` (new, in `ci-unit`); `check-engine-capabilities`
  keeps its current semantics; `check-docs`, `check-wiring`, `test-unit` re-run.
- No engine pin, skill, params file, Dockerfile, image or workflow is changed. No merge,
  no push to `main`, no second PR.
