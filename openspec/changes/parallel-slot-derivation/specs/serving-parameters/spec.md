# Spec: serving-parameters (new capability)

## ADDED Requirements

### Requirement: The parallel-sequence count is derived from the KV budget

The serve path SHALL derive the number of `-np` sequences from the memory the launch
already computed for this model on this card, not from a model-size threshold. The count
is floored at 1, capped at 2, pinned to 1 for an MTP model, and overridable by
`LLGENIE_PARALLEL` / `LLAMA_PARALLEL_SLOTS`.

#### Scenario: A second sequence's KV cache fits

- **GIVEN** a model whose weights cost 24 GiB, a KV cache of about 29 KB per token, and a
  4096-token context
- **WHEN** `parallel_slots` is asked for this launch on a 64 GiB card
- **THEN** it returns 2, because the weights plus two KV caches plus the reserve fit in 64 GiB

#### Scenario: A second sequence does not fit

- **GIVEN** the same model and context on a card exactly one KV cache smaller than the
  two-sequence requirement
- **WHEN** `parallel_slots` is asked
- **THEN** it returns 1

#### Scenario: MTP stays single-stream

- **GIVEN** a model whose GGUF header carries `nextn_layers > 0`
- **WHEN** `parallel_slots` is asked, with no operator override
- **THEN** it returns 1

#### Scenario: The operator override wins

- **GIVEN** `LLGENIE_PARALLEL=3` in the environment
- **WHEN** `parallel_slots` is asked for any model, including an MTP model
- **THEN** it returns 3, and a non-numeric override falls back to the derivation
