# Spec delta: engine-context-policy (context-policy)

## ADDED Requirements

### Requirement: The served context window is resolved by one stated policy

`scripts/context_policy.py` SHALL be the single home of the rule that decides what
context window an engine launch asks for, resolving in this order: the
`LLGENIE_CONTEXT` operator override (a value of `0` means ask for nothing), the
model's trained `context_length` as a ceiling, the KV/RAM budget
(`KV_MEMORY_SHARE` of the card at the documented bytes-per-token floor), and the
agent floor `AGENT_CONTEXT_FLOOR` (65,536) as the last resort. Every decision SHALL
carry the source and the reason, and `engine_skills.context()` SHALL render
`{context}` / `{context_flag}` from that decision rather than from a literal.

#### Scenario: The override wins over every other input

- **GIVEN** `LLGENIE_CONTEXT=131072` and a model trained for 262,144 tokens on a card
  whose KV budget is larger still
- **WHEN** `decide()` resolves the window for a `derived` engine
- **THEN** the window is 131072 and the source is `operator override`

#### Scenario: The trained ceiling is requested when the card can hold it

- **GIVEN** a `derived` engine, a model trained for 262,144 tokens, and a 24 GiB card
  (KV budget above that ceiling)
- **WHEN** the window is resolved with no override
- **THEN** the window is 262,144 and the source names the trained ceiling

#### Scenario: The KV budget caps the window when the card is smaller

- **GIVEN** a `derived` engine, a model trained for 262,144 tokens, and a 1 GiB card
  (KV budget 131,072 tokens)
- **WHEN** the window is resolved
- **THEN** the window is 131,072 and the source names the KV budget

#### Scenario: A card below the floor still gets the floor

- **GIVEN** a `derived` engine whose KV budget computes below 65,536 tokens
- **WHEN** the window is resolved
- **THEN** the window is 65,536 — llgenie never asks for less than the agent needs

### Requirement: Every engine skill declares how it participates

Each engine skill SHALL declare `context_policy` as one of `derived`, `pinned`,
`engine-decides` or `serve-path`, and the declaration SHALL agree with the launch the
skill renders: `derived` and `pinned` require a context flag in the launch,
`engine-decides` and `serve-path` require none. `make check-context-policy` SHALL exit
non-zero on a skill that declares nothing or whose declaration contradicts its launch,
and SHALL name the offending skill.

#### Scenario: An undeclared policy is a finding

- **GIVEN** a skill whose front matter carries no `context_policy`
- **WHEN** `findings()` runs on it
- **THEN** the gate reports the skill by id as declaring no policy, and the runtime
  falls back to the agent floor rather than silence

#### Scenario: A declaration contradicted by the launch is a finding

- **GIVEN** a skill declaring `derived` with no context flag in its launch, and another
  declaring `engine-decides` while carrying a `--context` flag
- **WHEN** the gate runs
- **THEN** both are reported, one for the missing flag and one for the flag that must not be there

#### Scenario: The shipped skills satisfy the gate

- **GIVEN** the 18 engine skills under `skills/engines/`
- **WHEN** `make check-context-policy` runs at the head
- **THEN** it exits 0, naming every engine's declared policy and its context flag

### Requirement: The decision is visible in `--dry` for every engine

The serve path SHALL print the resolved window and its source for an engine launch, not
only for the llama.cpp path, so a reviewer can see the chosen context without starting a
server (issue #244 acceptance criterion 3).

#### Scenario: An engine's dry run names the window and the rule

- **GIVEN** `llgenie --pick <model> --engine <id> --dry`
- **WHEN** the plan is printed
- **THEN** a `Context: …` line names the window (or that none is requested), its source,
  and the reason, and the printed command carries the matching flag
