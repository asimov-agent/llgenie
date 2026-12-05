## Why

Issue #245: a Strata launch carries no serving parameter at all. `llgenie --pick qwen3.8-flash-next-125b --engine strata --dry` prints
`llgenie-engine-strata <first shard> 11434` and nothing else, while the engine itself supports `--context`, `--kv`, `--kv-streaming`,
`--low-ram` and `--resident-budget-gib` (all documented in the pinned `setup.py`, ref `0a80d5e5ed2f3c7602efb9d697be71a6321abf62`).
The consequence measured on a 16 GB card / 62 GB host: the model is trained for 262,144 tokens and Strata reaches that window,
yet llgenie never asks for it and never says which KV type the cache uses or where it lives — the two denominators (the card the
launch can use and the host's RAM, issue #5924) are simply absent from the launch. Issue #243 (PR #5907) put the trained window and
the context ladder in the model map; issue #244 (PR #5916) made the window a stated policy. What is still missing is the KV
placement: which KV quant fits, and whether the cache stays on the card or streams to RAM.

## What Changes

- `scripts/context_policy.py` gains the KV-placement rule for engines that declare `kv_policy: derived`: the KV bytes per token
  come from the engine's own table at the pinned ref (Strata's `UD_FIT_KV_BYTES` × 13 attention layers), the window is the
  trained ceiling that `KV_MEMORY_SHARE` of the card can hold, the KV type is the smallest of the engine's types that fits, and
  the placement flags (`--kv-streaming`, `--low-ram`, `--resident-budget-gib`) follow from where the cache actually fits.
- The Strata skill declares `kv_policy: derived` and emits those flags in its `pre_launch`, so the generated
  `containers/engines/params/strata.json` carries them for `cuda` and `rocm` (issue #245 AC1).
- `scripts/engine_skills.py` renders the new placeholders from that decision, so a plan built for a 24 GiB card and one built for
  a 16 GiB card differ in KV type and placement (issue #245 AC2).
- `llgenie --pick ... --engine strata --dry` prints the KV placement next to the context line, and the generated start script
  carries the flags (issue #245 AC3).
- `make check-context-policy` reports the KV policy alongside the context policy.

## Out of scope

- Choosing the quant tier from the card rather than from system RAM is the tier-logic half of issue #245; it needs the
  per-quant resident-cost table and is filed separately as issue #246.
- Billing 8-bit KV types correctly in the llama.cpp serve path is issue #247 and is already fixed; this change does not touch
  `kv_bytes_per_element`.
