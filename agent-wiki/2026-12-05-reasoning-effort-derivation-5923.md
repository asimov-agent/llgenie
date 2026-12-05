# Reasoning effort derived from the window, not defaulted (issue #5923)

**Verified against:** the OpenSpec change `reasoning-effort-derivation`
(proposal + `specs/serving-parameters/spec.md`, 5 GIVEN/WHEN/THEN scenarios).
Issue #5923, split out of the llama.cpp serving-flag audit #91.

## What was measured

`scripts/llgenie_serve.py` enabled reasoning (`--reasoning on`,
`--reasoning-format deepseek`) but never named a level. llama.cpp's pinned engine
ref `779b413a673d8c05b3be7c7108bf5d5e45841f9b` defines `--reasoning-effort LEVEL`
("reasoning effort level given to the chat template: 'default' to keep the
template default, or a level such as 'minimal', 'low', 'medium', 'high', 'xhigh'
or 'max'"), verified by fetching `common/arg.cpp` at that ref.

## Decision

- The flag is emitted only when the chat template references `reasoning_effort` —
  a template that never reads the knob gets no flag.
- The level is the highest of llama.cpp's set whose thinking-token budget
  (`minimal` 256 … `max` 8192) fits 25% of the `-c` window the launch computed.
- `LLGENIE_REASONING_EFFORT` (legacy `LLAMA_REASONING_EFFORT`) overrides the
  derivation; an unrecognised value emits nothing.

## Why it matters

Left to the template default, a reasoning model can spend the whole window on
hidden thinking and return nothing visible — the failure the pr-fix-bot skill
already records for deepseek-v4-flash.

## Status

Implemented on `feat/reasoning-effort-derivation`; 264 tests pass in the serve +
seam-registry suites, including four new ones for the derivation.
