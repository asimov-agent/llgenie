## Why

The CI leg `linux / top-tier (run)` fails on every push to `main` (issue #6191). Six consecutive main
runs failed the identical assertion `dry run must list candidate rows` in
`tests/test_top_tier_acceptance.py::test_family_dry_run_known_lowend_one_provider`, and the failure
reproduces deterministically inside `llgenie/test:latest` at `a5cf9d606ba1e11093f1419504363fc6a897cbce`.

The arithmetic is the cause, not the Hub: the test pins an 8 GiB card and a 1 GiB headroom, `reserve_bytes`
(issue #5925) floors the reserve at `OS_OVERHEAD` (3 GiB), and the fit gate keeps a 1 GiB KV reserve. That
leaves 4 GiB of weight space, while the quality floor `MIN_TOP_TIER_GB` demands at least 4 GiB. The
admissible band is therefore empty for every real GGUF file, and `--download-top-tier` on an 8 GiB card
can never pick a model.

## What Changes

- Make the top-tier quality floor **relative to the pool being fitted**: the floor is the smaller of
  `MIN_TOP_TIER_GB` and `TIER_FLOOR_POOL_FRAC` (0.75) of the pool's weight space (pool minus the one
  reserve minus the KV reserve). The floor can never equal or exceed the space, so the band is never empty.
- Compute that weight space through the ONE reserve every fit decision already uses, so the quality filter
  and the fit gate read the same number.
- When nothing fits, print the arithmetic (card, reserve, KV reserve, weight space, the largest file seen
  but rejected) instead of a bare "nothing fits".
- Harden the acceptance test: assert every listed row satisfies `size + reserve + KV <= pinned card`, and
  print the whole stdout on failure instead of the last 400 characters.

## Impact

`linux / top-tier (run)` becomes deterministic and green; a small-card user gets a real pick instead of a
refusal; a "nothing fits" answer becomes diagnosable from the log alone. Affected:
`scripts/llgenie_serve.py`, `tests/test_llgenie_serve.py`, `tests/test_top_tier_acceptance.py`.
