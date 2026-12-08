## Tasks

- [x] File the work item as a GitHub issue in the repository's six-section shape (issue #6503, rendered by `scripts/issue_body.render`)
- [x] Point the four recipes that run a yaml-importing script at `$(PY)` (`mk/gates.mk:378`, `mk/gates.mk:384`, `mk/bots.mk:442`, `mk/agents.mk:9`)
- [x] Write `scripts/check_recipe_interpreter.py`: the scan reads the make files, classifies imports with `ast`, and measures both interpreters by running them
- [x] Add `make check-recipe-interpreter` (fails RED) and `make recipe-interpreter-report` (always exits 0) to `mk/gates.mk`
- [x] Wire both targets into the `ci-unit` sequence and classify them in `scripts/issue_bot_gates.py`
- [x] Cover the gate with `tests/test_recipe_interpreter.py` (finding, cleared finding, stdlib-only, sibling module, docstring prose, report exit)
- [x] Document the two targets in `docs/BOTS.md` and re-stamp the fleet census
- [x] Record the lane in `agent-wiki/` and `docs/changes.d/`, then regenerate the derived corpus
- [x] Verify every gate locally at the head before pushing: `make -s lint check-docs check-wiring check-fleet-docs-freshness check-wiki-index check-wiki-graph check-wiki-schema check-conflict-markers check-recipe-interpreter` and the `ci-unit` stage tests
