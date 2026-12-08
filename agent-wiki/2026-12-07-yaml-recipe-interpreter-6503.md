---
type: tooling
status: reviewed
last-reviewed: 2026-12-07
date: 2026-12-07
issue: 6503
related: ["[[2026-11-15-ci-discipline-gate-2701]]", "[[2026-12-06-wiki-schema-contract-6193]]"]
---

# A make recipe must name the interpreter its script needs (issue #6503)

## What was verified against the spec

- Measured on `origin/main` `21297f9ad1ddb8d88084876a4620544d1c848bba`: 404 recipe lines run
  `scripts/` with a bare interpreter; four of them run a script whose imports that interpreter
  cannot satisfy — `mk/agents.mk:9` (`hermes_skills_register.py`, yaml), `mk/bots.mk:442`
  (`check_agent_model_catalog.py`, yaml), `mk/gates.mk:378` and `mk/gates.mk:384`
  (`check_ci_discipline.py`, yaml). Each dies with `ModuleNotFoundError: No module named 'yaml'`
  on the host while passing in the CI container.
- All four now call `$(PY)`, the interpreter the Makefile resolves
  (`Makefile:54`: `PY := $(if $(wildcard $(VENV)/bin/python),$(VENV)/bin/python,python3)`).
- `make check-recipe-interpreter` scans the make files with
  `ast`, filters stdlib and repository modules, and probes both interpreters by running them; a
  finding exists only when the bare interpreter fails and the resolved one succeeds. It exits 1 on
  the four lines above, and 0 after the fix.
- `make recipe-interpreter-report` prints the census and exits 0, one report target per gate.
- Both targets are wired into `scripts/ci_unit.py`'s sequence and classified in
  `scripts/issue_bot_gates.py`'s DEFERRED map, so no gate in `ci-unit` is unclassified (issue #475).
- `tests/test_recipe_interpreter.py` covers the finding, the cleared finding, a stdlib-only script,
  a sibling repository module, docstring prose that is not an import, and the report's exit code.

## Key decisions

- The gate measures the interpreters instead of carrying a dependency list: a guessed list would
  call stdlib-only recipes defects and miss real ones.
- Prose inside a docstring is not an import; `ast` is the reader, with a regex fallback only for a
  file that will not parse.

## Current status

Landed on the feature branch; the `ci-unit` stage roster now counts 79 planned commands.
