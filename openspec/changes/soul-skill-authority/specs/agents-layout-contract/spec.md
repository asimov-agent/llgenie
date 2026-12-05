# Spec delta: agents-layout-contract

## ADDED Requirements

### Requirement: SOUL.md is authoritative over lane skills

The `agents/README.md` contract SHALL state that within one lane's tree, `SOUL.md` is
authoritative for lane rules, that a `skills/` file MUST NOT restate a SOUL-governed
rule in contradictory terms, and that when a fleet or SOUL rule changes every versioned
restatement in that lane lands in the same issue and PR. The layer table in
`docs/BOT-FLEET.md` SHALL mirror the clause and state that the byte-level sync gates
prove tree-to-live parity, not internal consistency.

#### Scenario: A reader of the contract learns which artefact wins

- **Given** a lane whose `SOUL.md` and a lane `SKILL.md` disagree on a rule
- **When** a maintainer reads `agents/README.md`
- **Then** the text names `SOUL.md` as authoritative for lane rules and requires
  contradictory restatements to be updated in the same issue and PR

#### Scenario: The byte gates are not mistaken for consistency checks

- **Given** `docs/BOT-FLEET.md`'s layer table at the PR head
- **When** a reviewer reads the layer table
- **Then** it states that `sync-agent-profile`/`agent_lanes_check` byte gates prove
  parity of tree and live copy, not agreement between SOUL and skills
