# Spec delta: agent-rule-sync

## ADDED Requirements

### Requirement: the profile AGENTS.md matches the repository file

`scripts/agent_rule_sync.py` MUST copy the repository `AGENTS.md` into a `llgenie-*` profile when the profile copy is missing or different. An equal copy MUST be left unchanged.

#### Scenario: the profile has no AGENTS.md

- **Given** a llgenie profile home with no `AGENTS.md`
- **When** the sync is applied
- **Then** the profile `AGENTS.md` equals the repository file

### Requirement: a soul copy does not drop a live line

The sync MUST refuse to write `SOUL.md` when a non-empty live line is absent from `agents/<profile>/SOUL.md`. It MUST write `SOUL.md` when the live file is missing lines the tree has and drops none.

#### Scenario: the live soul has a line the tree lacks

- **Given** a live `SOUL.md` that contains a line the tree file does not
- **When** the sync is applied
- **Then** the live file is unchanged and the verdict is refused

#### Scenario: the live soul is behind the tree

- **Given** a live `SOUL.md` whose lines are a subset of the tree file
- **When** the sync is applied
- **Then** the live file equals the tree file
