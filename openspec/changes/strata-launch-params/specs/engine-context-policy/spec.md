## ADDED Requirements

### Requirement: The KV cache type and placement are derived from the card and the host

llgenie SHALL derive Strata's `--kv`, `--kv-streaming` and `--low-ram` from the memory the
launch actually has, using the engine's own fit arithmetic (13 attention layers times the
per-token-per-layer table `fp16 2112 / int8 1056 / q4_0 576 / k8v4 816` bytes), and SHALL
print that derivation with its reason. The derived values SHALL reach the engine through the
launch environment, never as numbers baked into the frozen params.

#### Scenario: A card with room keeps the cache resident at the trained window

- **GIVEN** a 24 GiB card and a 62 GiB host
- **WHEN** the KV placement is resolved for the trained 262144 window
- **THEN** the answer is `int8` with `--kv-streaming off` and the source is the card
- **AND** the billed cache is `262144 * 13 * 1056` bytes

#### Scenario: A smaller card streams the cache instead of shrinking the window

- **GIVEN** a 16 GiB card (the reporting host: 15.99 GiB of VRAM) and a 62 GiB host
- **WHEN** the KV placement is resolved
- **THEN** the window stays at 262144 and the `int8` cache is streamed to RAM — the command
  the issue measured by hand (`--context 262144 --kv int8 --kv-streaming on`)
- **AND** a cache that does not fit the fifth of the card room left after the engine's runtime,
  draft layer and reserve is placed in RAM before the window is shortened
- **AND** the answer differs from the 24 GiB card's answer

#### Scenario: Nothing fits at the trained window, so the window steps down

- **GIVEN** a 2 GiB card and a 4 GiB host
- **WHEN** the KV placement is resolved
- **THEN** the window is one of the ladder `65536, 32768, 16384, 8192`
- **AND** the billed cache never exceeds the room that produced the choice

#### Scenario: Weights that do not fit host RAM are read from disk

- **GIVEN** 70 GiB of weights (Qwen3.8-Flash-Next 125B IQ3_XXS) on a 62 GiB host
- **WHEN** the KV placement is resolved
- **THEN** `--low-ram` is `mmap`
- **AND** when the weights do fit, llgenie emits nothing beyond the engine's own `auto`

#### Scenario: The operator pins the cache type

- **GIVEN** `LLGENIE_KV=int8` in the environment
- **WHEN** the KV placement is resolved on a card that would otherwise pick a smaller type
- **THEN** `int8` is used
- **AND** an unknown value is ignored rather than silently billed

#### Scenario: The frozen launch carries the indirection, not a number

- **GIVEN** `containers/engines/params/strata.json` generated from the skill
- **WHEN** the launch strings are read
- **THEN** they contain `${LLGENIE_CONTEXT:+--context $LLGENIE_CONTEXT}` and
  `${LLGENIE_KV:+--kv $LLGENIE_KV`
- **AND** they contain no baked `--context 65536`

### Requirement: A declared KV policy must match the launch that renders

The context-policy gate SHALL refuse an engine skill that declares `kv_policy: derived` but
renders no KV flag, and one that declares `kv_policy: engine-decides` but renders one.

#### Scenario: A derived skill that emits nothing is a finding

- **GIVEN** a skill with `kv_policy: derived` and a launch with no `--kv`
- **WHEN** the gate runs
- **THEN** the skill is reported

#### Scenario: The shipped skills agree with their launches

- **GIVEN** the 18 engine skills in the repository
- **WHEN** the gate runs
- **THEN** it reports no finding, and Strata is listed as `derived` for both context and cache
