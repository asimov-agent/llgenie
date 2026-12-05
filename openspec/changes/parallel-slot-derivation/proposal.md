# parallel-slot-derivation

## Why

`scripts/llgenie_serve.py` chooses `-np` (parallel sequences) from a flat size rule:
`2` when the model is under 10 GB, `1` otherwise (issue #5921, flag audit #91 gap 2.5).
The same launch a few lines earlier computes the card, the weights, the KV quant and the
context window - so the parallel flag can contradict the arithmetic that sized the KV
cache. A 16 GB card with a 12 GB model and a 4096-token context gets 2 sequences because
of a threshold, not because two sequences fit.

## What Changes

- Add `parallel_slots(meta, ctx, card_bytes, quant)`: the number of `-np` slots derived
  from the KV budget the launch already computed, floored at 1, capped at
  `PARALLEL_SLOTS_MAX` (2), pinned to 1 for an MTP model, and overridable by
  `LLGENIE_PARALLEL` / `LLAMA_PARALLEL_SLOTS`.
- `build_command` emits that value instead of the size threshold.
- Pin it with hermetic tests: a card with room for two sequences, a card without, the
  MTP pin, and the operator override.

## Capability

`serving-parameters` - the launch parameters of a serve path are derived from the
measurements the launch made, not from a constant.
