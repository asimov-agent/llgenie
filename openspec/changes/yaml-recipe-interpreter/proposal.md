## Why

Four make recipes run scripts that `import yaml` with the bare `python3` on PATH. On a host that
interpreter has no yaml, so `make check-ci-discipline` and `make check-agent-model-catalog` die with
`ModuleNotFoundError: No module named 'yaml'` before reading anything, while the same gates pass in
the CI container. A gate nobody can run locally cannot be verified before a push, and a red run it
produces says nothing about the rule it claims to enforce (issue #6503, measured on `main` at
`21297f9ad1ddb8d88084876a4620544d1c848bba`).

## What Changes

- The four recipes that run a yaml-importing script call it through `$(PY)`, the interpreter the
  Makefile already resolves.
- A new gate, `make check-recipe-interpreter`, fails when a recipe names a bare interpreter for a
  `scripts/` script whose imports that interpreter cannot satisfy. The verdict is measured by
  probing both interpreters, not by a guessed dependency list.
- A new report, `make recipe-interpreter-report`, prints the census and always exits 0.
- Both targets are wired into the `ci-unit` battery and classified in the gate roster.

## Impact

Affected specs: `tooling`. Affected code: `mk/gates.mk`, `mk/bots.mk`, `mk/agents.mk`,
`scripts/check_recipe_interpreter.py`, `tests/test_recipe_interpreter.py`,
`tests/test_ci_unit_stage.py`, `scripts/issue_bot_gates.py`, `docs/BOTS.md`.
