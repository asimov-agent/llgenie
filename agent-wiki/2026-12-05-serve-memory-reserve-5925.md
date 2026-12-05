# One memory reserve for every fit decision (issue #5925)

**Verified against:** OpenSpec change `serve-memory-reserve`, capability `serving-memory`,
requirement "Every fit decision uses one memory reserve" (3 scenarios). Issue #5925, split
out of the llama.cpp serving-flag audit, issue #91, gap 2.1.

## What was measured first

At `origin/main` `60e9f3aee3a71b8f68487adbd9c93f87ecff7e41`, `scripts/llgenie_serve.py`
answered "how much memory must stay free" twice:

- the fit gate (`discover_top_tier`) used the dynamic `read_current_headroom_bytes()`;
- the launch budget in `kv_quant_for`, `gpu_offload_layers` and `context_kv_budget_bytes`
  subtracted the flat `OS_OVERHEAD = 3 GiB`.

## Decision

`reserve_bytes(pool_bytes, headroom_bytes=None)` is now the single source of that number:
the measured headroom, floored at `OS_OVERHEAD`, clamped by `RESERVE_MAX_POOL_FRAC = 0.5`
so a pool is never asked to keep free more than half of itself - and the floor wins when
the clamp would fall below it. All four sites - the three budget functions and the tier fit
gate - read it. The floor keeps an unmeasured host byte-identical to before.

The clamp's first cut let a 2 GiB card keep only 1 GiB free, which made
`gpu_offload_layers` claim 4 of 65 layers resident for a 5.93 GB model that does not fit
on that card at all; the full unit suite caught it in 20 pinned launch cases
(`test_mocked_llgenie_start_each_prism_quant_at_each_vram`,
`test_mocked_llgenie_start_stock_model_at_each_vram`). The floor is now applied after the
clamp, so a pool smaller than the floor keeps the floor.

The four remaining gaps of the audit were filed as their own issues rather than folded into
this lane: `-np` derivation #5921, `--jinja` gating #5922, the reasoning-effort flag #5923,
and the card-RAM versus total-RAM duality #5924.

## Status

`tests/test_kv_quant_bytes.py` gained six tests (37 passed in that file); the mocked launch
cases in `tests/test_llgenie_serve.py` that the clamp broke now pass, and the OpenSpec
change validates. Awaiting the PR and its CI verdict.
