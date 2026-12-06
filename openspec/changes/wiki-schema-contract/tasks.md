# Tasks: wiki-schema-contract

- [x] Write `agent-wiki/SCHEMA.md`: page types, required shape, archive rule, rendered-artifact rule
- [x] Implement `scripts/wiki_schema.py`: `find_violations`, `report`, `check`, `baseline`, `maintain`
- [x] Record `data/wiki-schema-baseline.json` from the census at landing (14 `no-title`, 1 `no-ref`)
- [x] Add the Makefile targets `wiki-schema-report`, `check-wiki-schema`, `wiki-schema-baseline`, `wiki-maintain` with `## help` lines and `.PHONY` entries
- [x] Insert `make check-wiki-schema` into `scripts/ci_unit.py` after `make check-docs` and classify it in `scripts/issue_bot_gates.py` (DEFERRED, with the reason)
- [x] Write `tests/test_wiki_schema.py` covering every scenario in `specs/agent-wiki/spec.md`
- [x] Update `tests/test_ci_unit_stage.py` for the inserted gate (sequence order + target count)
- [x] Prove the pair locally: `make wiki-schema-report` prints the census with rc 0 and `make check-wiki-schema` exits 0 at this head
- [x] Prove the gate is not vacuous: a page with no title added to the corpus makes `check` exit 1 naming it (proved in `tests/test_wiki_schema.py`, and by running `check` before the baseline existed — 21 findings, rc 1)
