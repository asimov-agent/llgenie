## ADDED Requirements

### Requirement: The instruction corpus has a measured ceiling

The repository SHALL define a ceiling for every instruction file it ships — `AGENTS.md` in bytes,
each profile `SOUL.md` in lines, each profile `SKILL.md` in characters — and a target that measures
each file against it.

#### Scenario: A corpus inside every ceiling greens

- **Given** a tree whose `AGENTS.md`, `SOUL.md` and `SKILL.md` files are all under their ceilings
- **When** `make check-agents-budget` runs
- **Then** the target exits 0 printing the census

#### Scenario: A first-time breach reddens

- **Given** a tree whose `AGENTS.md` exceeds 20,000 bytes and has no row in
  `data/agents-budget-baseline.json`
- **When** `make check-agents-budget` runs
- **Then** the target exits 1 naming the file, the measured size and the ceiling

#### Scenario: Grandfathered debt may only shrink

- **Given** a file recorded in the baseline at 110,346 bytes
- **When** the same file measures 110,346 bytes or less
- **Then** the gate exits 0, and exits 1 the moment it measures more

#### Scenario: The report never fails a lane

- **Given** a corpus with files over budget
- **When** `make agents-budget-report` runs
- **Then** it prints each over-budget file with its grandfathered row and exits 0

### Requirement: The budget gate is wired the way every gate is wired

Every target that the budget adds SHALL run in the `ci-unit` sequence, be classified in the
gate-classification map, and belong to a package layer.

#### Scenario: The wiring guard sees the new script

- **Given** `scripts/agents_budget.py` in the tree
- **When** `make check-wiring` and `make check-package-layers` run
- **Then** both exit 0: the script is reachable from a target CI runs and sits in a named layer
