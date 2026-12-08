## ADDED Requirements

### Requirement: A recipe names the interpreter that can satisfy its script's imports

Every make recipe that runs a `scripts/` script importing a module outside the standard library and
outside the repository MUST name `$(PY)`, the interpreter the Makefile resolves. The gate decides by
measuring both interpreters, never by a guessed dependency list. The report counterpart MUST print
the census and exit 0.

#### Scenario: A bare recipe cannot import what its script needs

Given a make file whose recipe runs `python3 scripts/example.py` and `scripts/example.py` imports `yaml`,
When `make check-recipe-interpreter` scans the tree and the probe reports the bare interpreter cannot import `yaml` while the resolved one can,
Then the gate exits 1 and names `mk/gates.mk:2` and the module `yaml`.

#### Scenario: The resolved interpreter clears the finding

Given the same recipe written as `$(PY) scripts/example.py`,
When `make check-recipe-interpreter` scans the tree,
Then the gate exits 0 with no finding.

#### Scenario: A stdlib-only script is not a finding

Given a recipe that runs `python3 scripts/example.py` where the script imports only standard-library modules,
When `make check-recipe-interpreter` scans the tree,
Then the gate exits 0, because no wheel is needed and the interpreter choice is not a defect.

#### Scenario: Repository code is not a dependency

Given a script that imports a sibling module living in the tree,
When the gate classifies its imports,
Then that module is not counted as third-party, so the recipe stays clean.

#### Scenario: The report never reddens a lane

Given a tree that contains a finding,
When `make recipe-interpreter-report` runs,
Then the census is printed and the target exits 0.
