## ADDED Requirements

### Requirement: A lane may not commit the scratch its own tools write

The repository shall not carry `.review-records/` files, `cache/` files, or a script at the repository
root, and a gate shall name any such path a branch adds.

#### Scenario: a clean lane passes

- **Given** a branch whose only added path is under `scripts/`
- **When** `make check-lane-scope` runs against `origin/main`
- **Then** the target prints `OK` and exits 0

#### Scenario: committed review records are a finding

- **Given** a branch that adds `.review-records/pr3083-evidence.md`
- **When** `make check-lane-scope` runs
- **Then** the target exits 1 and names that path

#### Scenario: a committed runtime cache is a finding

- **Given** a branch that adds `cache/acceptwave/posted.json`
- **When** `make check-lane-scope` runs
- **Then** the target exits 1 and names that path

#### Scenario: a helper script at the root is a finding

- **Given** a branch that adds `measure_claims.py` at the repository root
- **When** `make check-lane-scope` runs
- **Then** the target exits 1 and names that path

#### Scenario: the report half never fails

- **Given** a branch that adds scratch
- **When** `make lane-scope-report` runs
- **Then** it prints every finding and exits 0

#### Scenario: the scratch is ignored before it is ever staged

- **Given** a worktree in which `.review-records/` and `cache/acceptwave/` exist
- **When** git is asked what it would commit
- **Then** neither directory appears, because `.gitignore` names both
