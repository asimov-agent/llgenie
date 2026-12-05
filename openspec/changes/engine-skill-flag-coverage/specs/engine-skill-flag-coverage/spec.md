# Spec delta: engine-skill-flag-coverage

## ADDED Requirements

### Requirement: every documented launch flag is emitted or marked operator-only

`scripts/check_engine_skill_flags.py` MUST read every `skills/engines/<id>/SKILL.md` and, for each
`--flag` documented inside a section whose heading names `Hardware parameters` or `Fork-only`,
require that the flag is either emitted by the committed params of at least one backend variant of
that engine (`pre_launch`, `launch`, `post_launch`, `env`, `run_args`) or declared
`(operator-only)` — on the line that documents it or on that section's heading. A flag that is
neither MUST be reported as a finding, and the check MUST exit 1.

#### Scenario: a documented flag is emitted

- **Given** a skill whose hardware section documents `--kv int8` and whose generated `pre_launch`
  contains `--kv`
- **When** `make check-engine-skill-flags` runs
- **Then** the engine produces no finding and the exit code is 0

#### Scenario: a documented flag is never emitted and is unmarked

- **Given** a skill whose hardware section documents `--resident-budget-gib` and whose generated
  launch contains no such flag
- **When** `make check-engine-skill-flags` runs
- **Then** the finding names the engine, the flag, and the section, and the exit code is 1

#### Scenario: the drift is declared operator-only

- **Given** the same skill, with `(operator-only)` written on the line that documents
  `--resident-budget-gib`
- **When** `make check-engine-skill-flags` runs
- **Then** the flag is exempt and the exit code is 0

### Requirement: the gate is wired to a target CI runs

`make check-engine-skill-flags` MUST be a declared `.PHONY` make target that CI runs as part of
`ci-unit`, and `scripts/issue_bot_gates.py` MUST classify it (FAST or DEFERRED) so the wiring guard
`make check-workflows`/`make issue-bot-gates` does not red on an unclassified gate. A
`make engine-skill-flag-report` target MUST print the same census without failing.

#### Scenario: an unclassified new gate is caught

- **Given** a `ci-unit` step that runs `make check-engine-skill-flags`
- **When** `python3 scripts/issue_bot_gates.py check` runs
- **Then** the gate is classified as deferred with a reason and the check exits 0
