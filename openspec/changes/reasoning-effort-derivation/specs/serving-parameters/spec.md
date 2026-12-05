## ADDED Requirements

### Requirement: Reasoning effort is derived from the model and the budget, never blind

The serve path SHALL emit `--reasoning-effort` only when the model's chat template
reads the `reasoning_effort` knob, and SHALL choose the level from the thinking-token
budget the launch already computed for the context window. An operator seam
(`LLGENIE_REASONING_EFFORT`, legacy `LLAMA_REASONING_EFFORT`) wins over the
derivation; an unrecognised seam value SHALL emit no flag.

#### Scenario: A template that reads the knob gets the highest level its window carries

- **GIVEN** a GGUF whose chat template references `reasoning_effort` and whose
  computed context is 2048 tokens
- **WHEN** `build_command` assembles the llama.cpp argv
- **THEN** the argv contains `--reasoning-effort low` (512 thinking tokens is the
  largest level within 25% of the 2048-token window)

#### Scenario: A wide window carries the top level

- **GIVEN** the same model at a 65536-token context
- **WHEN** `build_command` assembles the argv
- **THEN** the argv contains `--reasoning-effort max`

#### Scenario: A template that never reads the knob gets no flag

- **GIVEN** a GGUF detected as a reasoning model whose chat template contains no
  `reasoning_effort` reference
- **WHEN** `build_command` assembles the argv
- **THEN** the argv contains `--reasoning on` and no `--reasoning-effort`

#### Scenario: The operator seam overrides the derivation

- **GIVEN** `LLGENIE_REASONING_EFFORT=high` in the environment
- **WHEN** `build_command` assembles the argv for a template that reads the knob
- **THEN** the argv contains `--reasoning-effort high`

#### Scenario: An unrecognised seam value emits nothing

- **GIVEN** `LLGENIE_REASONING_EFFORT=banana`
- **WHEN** `build_command` assembles the argv
- **THEN** no `--reasoning-effort` appears, and no other flag changes
