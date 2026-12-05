# Spec: serving-parameters (delta)

## ADDED Requirements

### Requirement: `--jinja` is emitted only for a Jinja chat template

The serve path SHALL emit the `--jinja` launch flag only when the GGUF header's chat
template actually contains Jinja syntax (`{{` or `{%`). An absent or empty template SHALL
not emit the flag, exactly as before. The derivation SHALL be overridable by the
`LLGENIE_JINJA` / `LLAMA_JINJA` seam.

#### Scenario: A Jinja template gets the flag

- **GIVEN** a model whose `chat_template` contains `{% if role %}`
- **WHEN** the launch command is built
- **THEN** the command contains `--jinja`

#### Scenario: A template with no Jinja syntax does not

- **GIVEN** a model whose `chat_template` is a plain prompt with no `{{` or `{%`
- **WHEN** the launch command is built
- **THEN** the command contains no `--jinja`

#### Scenario: No template at all

- **GIVEN** a model whose header carries no chat template
- **WHEN** the launch command is built
- **THEN** the command contains no `--jinja`

#### Scenario: The operator override wins over the derivation

- **GIVEN** `LLGENIE_JINJA=off` and a model with a Jinja template
- **WHEN** the launch command is built
- **THEN** the command contains no `--jinja`, and with `LLGENIE_JINJA=1` a plain-text
  template's command does contain it
