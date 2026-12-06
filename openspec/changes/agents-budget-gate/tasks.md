# Tasks: agents-budget-gate

- [x] Measure every instruction file the budget covers (`AGENTS.md` bytes, `SOUL.md` lines, `SKILL.md` chars) in `scripts/agents_budget.py`
- [x] Define the ceilings in one place: 20,000 bytes, 40 lines, 100,000 characters
- [x] Record the grandfathered debt in `data/agents-budget-baseline.json` (14 files on `origin/main` `bc80ab9d8`)
- [x] Add `make agents-budget-report` and `make check-agents-budget` to `mk/gates.mk` with `.PHONY`
- [x] Insert the gate into `scripts/ci_unit.py::MAKE_SEQUENCE` after `make check-agent-profiles-ratchet` and document the insert in the `#:` block
- [x] Classify the gate in `scripts/issue_bot_gates.py::DEFERRED` (issue #475)
- [x] Put `agents_budget` in the `Structural gates` package layer (issue #795)
- [x] Write `tests/test_agents_budget.py`: under-budget green, first-time breach red, grandfathered shrink green, growth past baseline red, report never fails, wiring assertions, shipped-baseline consistency
- [x] Update `tests/test_ci_unit_stage.py` for the 63-command sequence
- [x] Document the two targets in `docs/BOTS.md` (README-linked) so `make check-docs` covers them
- [x] Land the dated wiki record and its `docs/changes.d/` fragment
- [x] Verified before the push: `make check-agents-budget` rc 0, `make agents-budget-report` rc 0, `pytest tests/test_agents_budget.py tests/test_ci_unit_stage.py tests/test_issue_bot_gates.py` rc 0, `make -s lane-preflight` rc 0
