# Proposal: measure the top-tier fit band on more than one card

## Why

`make ci-top-tier` pins a single card size (`mk/tests.mk:78`, `CARD_BYTES_16`) and the acceptance
battery re-pins its own cards inside the test body (`tests/test_top_tier_acceptance.py:399`
48 GB, `:450` 8 GB). CI therefore measures one point on a sliding scale: a candidate that passes
at 16 GiB never meets the fit gate at 8 GiB, so the stage cannot tell whether the cards it claims
to support actually fit.

Measured at head `a3500e7de`: the `top-tier` job has exactly one matrix axis (`row`), and the only
card constant in the stage is `17179869184`.

## What changes

- The card sizes become a pinned axis: `pipeline.yml`'s `top-tier` job gains `card: [16, 8]`, and
  each cell calls `make ci-top-tier CARDS=<card>`. Every card size reports its own check name.
- `make ci-top-tier` defaults to `TOP_TIER_CARDS = 16 8`, so the stage itself runs the acceptance
  battery against two card sizes; the heavy serve/cli legs (`ci-top-tier-serve-legs`) still run
  once, on the primary card.
- `mk/tests.mk` derives `LLAMA_RAM_BYTES` from `CARD_GIB` (8, 16, 48 GiB) and reddens on an
  unknown pin instead of silently falling back.
- The acceptance tests read the pin the stage supplied rather than inventing one.

## Not covered

- Nothing else: the deferred half of this change (the 48 GiB cell, issue #6242) is now in scope.
