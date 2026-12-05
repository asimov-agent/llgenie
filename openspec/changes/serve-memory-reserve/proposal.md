# Proposal: one memory reserve for every fit decision

## Why

Issue #5925 (split out of the llama.cpp flag audit, issue #91, gap 2.1). Measured at
`origin/main` `60e9f3aee3a71b8f68487adbd9c93f87ecff7e41`: `scripts/llgenie_serve.py` keeps
two answers to the same question, "how much memory must stay free".

- The fit gate in `discover_top_tier` (lines 1043, 1178, 1382) uses the dynamic
  `read_current_headroom_bytes()` — wired memory + 1 GB, capped at 45% of total,
  overridable with `LLGENIE_HEADROOM_BYTES`.
- The launch budget arithmetic in `kv_quant_for` (line 498), `gpu_offload_layers` (line 545)
  and `context_kv_budget_bytes` (line 564) subtracts the flat `OS_OVERHEAD = 3 GiB` (line 96).

One launch therefore decides "this model fits" with one reserve and "this is the context,
KV quant and layer count" with another. On a host where the real OS/desktop cost is
measurable, the two numbers diverge, and nothing in the repo checks that they stay in step.

## What changes

- Add `reserve_bytes(pool_bytes, headroom_bytes=None)` to `scripts/llgenie_serve.py`: the
  measured headroom, floored at `OS_OVERHEAD`, clamped so a pool never reserves more than
  half of itself.
- Route the three budget call sites through it. `OS_OVERHEAD` stays exported as the floor,
  so a host with no measurement gets exactly today's numbers.
- Pin the agreement with hermetic tests over a measured host and an unmeasured one.

## Out of scope

The other gaps the audit lists each live in their own issue: `-np` derivation (#5921),
`--jinja` gating (#5922), the missing reasoning-effort flag (#5923), and the card-RAM versus
total-RAM duality (#5924). This change touches only the reserve.
