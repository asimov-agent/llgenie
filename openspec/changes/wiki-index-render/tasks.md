# Tasks

- [x] Write the OpenSpec change (proposal, spec with Given/When/Then, this list)
- [x] Implement `scripts/wiki_index.py`: note census, topic taxonomy, index render, log seed, report, check, append
- [x] Render `agent-wiki/index.md` and seed `agent-wiki/log.md` into the tree, with an issue reference in each header so `make check-docs` accepts them
- [x] Add `docs/changes.d/index.md` and `docs/changes.d/log.md` fragments so the two generated artifacts are indexed
- [x] Add the four targets to `mk/gates.mk` with `##` help lines and `.PHONY` entries
- [x] Wire `make check-wiki-index` into `scripts/ci_unit.py` and classify it in `scripts/issue_bot_gates.py`
- [x] Put `scripts/wiki_index.py` in a `scripts/package-layers.json` group
- [x] Write `tests/test_wiki_index.py` covering: render determinism, a missing row reddens the check, an index entry pointing at a deleted page reddens it, the report never fails, append writes one dated line
- [x] Update `tests/test_ci_unit_stage.py` for the new target count
- [x] Document the lane in `docs/BOTS.md` and regenerate the target table with `make bots-targets-index`
- [x] Name the targets in the owning profile's skill (`references/wiki-index-render.md` + the SKILL.md pointer); the SOUL bullet awaits the owner's consent for a protected-file write
- [x] Record the lane in `agent-wiki/2026-12-06-wiki-index-render.md` and its fragment
- [x] Prove locally: `make wiki-index-report`, `make check-wiki-index`, `make -s check-docs`, `make -s check-wiring`, `make lane-preflight`, `make -s openspec-validate NAME=wiki-index-render`, the new tests in `llgenie/test:latest`
