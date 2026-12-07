# Tasks

- [x] Write the OpenSpec change (proposal, spec with Given/When/Then, this list)
- [x] Implement `scripts/wiki_entities.py`: manifest census, per-lane render, report, check
- [x] Render `agent-wiki/entities/<profile>.md` for all 13 lanes into the tree
- [x] Add `wiki-entity-build`, `wiki-entity-report`, `check-wiki-entities` and
      `check-fleet-entity-pages` to `mk/gates.mk` with `##` help lines and `.PHONY` entries
- [x] Wire both check targets into `scripts/ci_unit.py` and classify them in
      `scripts/issue_bot_gates.py`; place `scripts/wiki_entities.py` in a
      `scripts/package-layers.json` group
- [x] Write `tests/test_wiki_entities.py` covering: one page per lane, a missing page reddens, a
      thin `## Sources` reddens, a dangling source reddens, a dangling wikilink reddens, a
      hand-edited page is stale, an entity naming no lane reddens, the report never fails, and the
      ARCHITECTURE roster pointer check
- [x] Update `tests/test_ci_unit_stage.py` for the new target count (59 -> 61)
- [x] Reference every lane's entity page from `docs/ARCHITECTURE.md`'s fleet roster and document the
      lane in `docs/BOTS.md`; regenerate the target table with `make bots-targets-index`
- [x] Record the lane in `agent-wiki/2026-12-06-wiki-entity-pages-6215.md` and its
      `docs/changes.d/2026-12-06-wiki-entity-pages-6215.md` fragment
- [x] Prove locally: `make wiki-entity-report`, `make check-wiki-entities` (rc 0, "13 lane page(s)
      match the tree"), `make check-fleet-entity-pages` (rc 0), `make -s check-docs` (rc 0),
      `make lint` (rc 0), `pytest tests/test_wiki_entities.py tests/test_ci_unit_stage.py
      tests/test_issue_bot_gates.py tests/test_package_layers.py tests/test_changes_index.py` in
      `llgenie/test:latest` (53 passed), `make lane-preflight` and
      `make -s openspec-validate NAME=wiki-entity-pages`
- [x] Land the entity-page behaviour in the owning SOUL so the live profile stops being bigger than the tree (proven: `make -s sync-agent-profile PROFILE=llgenie-documentation-maintainer CHECK=1` rc=0, 34 file(s) match byte for byte)
- [x] Validate this change (proven: `NAME=wiki-entity-pages make -s openspec-validate` rc=0)

