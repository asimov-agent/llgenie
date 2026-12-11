## ADDED Requirements

### Requirement: The wiki lane preloads the Karpathy wiki skill

The documentation lane SHALL carry `skills/llm-wiki/SKILL.md` in its committed tree, and that skill
SHALL name, layer by layer, which file and which `make` target maintains each Karpathy layer of
`agent-wiki/`.

#### Scenario: A lane reader finds the mapping in the committed tree

- **Given** `agents/llgenie-documentation-maintainer/skills/llm-wiki/SKILL.md` on `origin/main`
- **When** the mapping section is read
- **Then** it names `agent-wiki/SCHEMA.md`, `agent-wiki/index.md`, `agent-wiki/log.md`,
  `agent-wiki/entities/`, `data/wiki-graph.json` and `docs/changes.d/` with their targets
- **And** `make -s check-agent-skills` exits 0 with the skill present

## MODIFIED Requirements

### Requirement: The documentation lane's instructions are reproducible from the committed tree

The documentation lane's Hermes profile SHALL be a byte-for-byte copy of
`agents/llgenie-documentation-maintainer/`: no file in the live profile may carry text the tree does
not, and the sync guard's refusal (`Sync is one-way (tree → live)`) must be cleared by folding the
live text into the tree, never by forcing the sync of uncommitted prose (issue #791).

#### Scenario: The live-only wiki prose is folded into the tree

- **Given** `make -s sync-agent-profile PROFILE=llgenie-documentation-maintainer CHECK=1` reports a
  differing file whose live copy is larger
- **When** the lane folds that prose into `agents/llgenie-documentation-maintainer/` and re-syncs
- **Then** `CHECK=1` reports "OK: 34 file(s) ... match ... byte for byte"
- **And** `make -s check-agent-profiles` reports no live-longer finding for that profile

#### Scenario: Recovery advice never contradicts the CI discipline rule

- **Given** a live profile whose SKILL.md tells the lane to recover a red lane with
  `gh run rerun <id> --failed`
- **When** the fold writes the tree copy
- **Then** the tree names the sanctioned recovery — file the drift, push the re-pin, keep the PR open —
  and carries no rerun instruction
- **And** `make -s check-ci-discipline` stays green (issue #2701)

#### Scenario: The fold keeps the budget ratchet green

- **Given** `SKILL_MAX_CHARS = 100_000` and a shrink-only baseline row of 180 lines for the SOUL
- **When** the folded text is added
- **Then** `make -s check-agents-budget` exits 0 with no new violation
- **And** the redundant restatements that made room are removed in the same commit
