# Top-tier fit floor is measured against the pool (issue #6191, PR pending)

**Date:** 2026-12-06. **Issue:** [#6191](https://github.com/asimov-agent/llgenie/issues/6191).
**OpenSpec change:** `openspec/changes/fix-top-tier-fit-floor`. **Branch:** `feat/top-tier-fit-band`.

## What was broken

`linux / top-tier (run)` failed on every push to `main` from `040219b52` (#5926) onward — measured on
runs 47594015615, 47576421908, 47575370557, 47570387855, 47568694290 and 47562365102, all with the same
assertion `dry run must list candidate rows` in
`tests/test_top_tier_acceptance.py::test_family_dry_run_known_lowend_one_provider`. It is arithmetic, not
a Hub flake: the test pins an 8 GiB card and a 1 GiB headroom, `reserve_bytes` (issue #5925) floors the
reserve at `OS_OVERHEAD` (3 GiB), the fit gate keeps 1 GiB for KV, so the weight space is exactly
`MIN_TOP_TIER_GB` (4.0 GB). The band `[4.0 GB, 4.0 GiB]` admits nothing real.

## What changed

- `scripts/llgenie_serve.py`: `TIER_FLOOR_POOL_FRAC = 0.75`, `TOP_TIER_KV_RESERVE_BYTES = 1 GiB`, and
  `fit_floor_bytes(pool, reserve, kv_reserve)` — the floor is the smaller of `MIN_TOP_TIER_GB` and 75 % of
  the pool's weight space. `discover_top_tier` filters with that floor and fills a `stats` dict; the CLI
  prints the card, the reserve, the KV headroom, the weight space and the largest file it saw when nothing
  fits.
- `tests/test_llgenie_serve.py`: four hermetic tests — the 8 GiB floor is 3 GiB, the 48 GiB floor stays 4
  GiB, every pool from 4 to 512 GiB has a non-empty band, an 8 GiB pool offers the largest fitting quant,
  and the nothing-fits line names its own numbers.
- `tests/test_top_tier_acceptance.py`: the live dry run now asserts every listed row fits the pinned card,
  and prints the whole stdout when it does not.

## Verified

- `pytest tests/test_llgenie_serve.py` (head `a5cf9d606` + this change): 265 passed.
- The previously failing test in `llgenie/test:latest` with its own 8 GiB / 1 GiB pins: 1 passed, 54.85 s.
- The full `tests/test_top_tier_acceptance.py` acceptance battery in the same image with the make pin
  `LLAMA_RAM_BYTES=17179869184`: see `~/.hermes/cache/scratch/top-tier-acceptance-full.log`.

## Decision

The reserve stayed single-sourced (#5925's intent). The fix did not raise the CI-pinned card or drop the
quality floor: it made the floor proportional to the space the pool actually has, so a 8 GiB card gets its
best fitting quant and a 48 GiB card is unaffected.
