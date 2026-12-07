# Top-tier CI measures the fit band on more than one card (issue #6201)

**Issue:** [#6201](https://github.com/asimov-agent/llgenie/issues/6201)
**Gate:** `make ci-top-tier`, `make ci-top-tier-card`, `make ci-top-tier-serve-legs`
**Test:** `tests/test_ci_slow_rows.py`

## What was measured

At `origin/main` `a3500e7de` the `top-tier` job had one matrix axis (`row`) and one card constant:
`mk/tests.mk` pinned `LLAMA_RAM_BYTES=17179869184`, while
`tests/test_top_tier_acceptance.py` re-pinned its own cards — 48 GB at line 399 and 8 GB at line 450.
One point on a sliding scale: a candidate that fits 16 GiB never meets the fit gate on 8 GiB, so the
stage could not say whether the cards it claims to support actually fit.

## What was decided

- The card sizes live in the Makefile (`TOP_TIER_CARDS ?= 16 8`) and in the workflow
  (`card: [16, 8]` beside `row`). Each cell calls `make ci-top-tier CARDS=<card>`, which names
  a check per card size in the PR/CI verdict.
- `ci-top-tier` splits so the heavy download/serve legs stay once: the primary card runs
  `ci-top-tier-card` then `ci-top-tier-serve-legs`; every remaining card runs the battery only.
- `mk/tests.mk` maps `CARD_GIB` (8, 16, 48 GiB) to bytes and reddens an unknown pin with the known
  list named, rather than falling back to a default silently.
- The acceptance cases `setdefault` the pin: they inherit what the stage exported, and only carry a
  default so a bare `pytest` run on a dev host still works.

## Verified

- `pytest tests/test_ci_slow_rows.py tests/test_ci_images.py -q` — 87 passed; the new case
  `test_the_card_axis_is_pinned_and_reports_a_check_per_card_size` pins the axis, the `CARDS=` call
  and the Makefile defaults.
- `make -n ci-top-tier` expands `CARD_GIB=16` and `CARD_GIB=8` with `LLAMA_RAM_BYTES=17179869184`
  and `LLAMA_RAM_BYTES=8589934592`; `make -n ci-top-tier CARDS=7` prints
  `unknown CARD_GIB=7 - the pinned cards are 8, 16 and 48 GiB (issue #6201)`.
- `make -s check-docs` and `make -s check-workflows` are green with the new targets documented.
- The acceptance battery ran in the test container for both pins: `make test-top-tier-ci CARD_GIB=16` rc=0 (15 passed in 375.97s) and `make test-top-tier-ci CARD_GIB=8` rc=0 (15 passed in 368.55s). The 8 GiB run is what exposed the stale assertion: `discover_top_tier` offered a 3.86 GiB quant and the test still compared it with the global `MIN_TOP_TIER_GB = 4.0`, which an 8 GiB pool cannot reach by design (issue #6191).

## Pitfall

Make does not do shell arithmetic: `LLAMA_RAM_BYTES=$((${CARD_GIB} * 1073741824))` expands to an
empty value because make reads `$((` as a variable reference. Pin the bytes explicitly
(`CARD_BYTES_8`, `CARD_BYTES_16`, `CARD_BYTES_48`) or compute them in the shell, never inside the
make expansion.
