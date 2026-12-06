# Tasks: ci-top-tier-card-cells

- [x] Read the current stage: `mk/ci.mk` `ci-top-tier`, `mk/tests.mk:73-78`, `pipeline.yml` top-tier job, `tests/test_top_tier_acceptance.py` card pins (proven: `grep -n 'LLAMA_RAM_BYTES' mk/tests.mk tests/test_top_tier_acceptance.py` rc=0, 4 hits — the pins were in the test bodies)
- [x] Pin the card sizes in the Makefile: `TOP_TIER_CARDS ?= 16 8`, `CARDS ?= $(TOP_TIER_CARDS)`, `CARD_BYTES_8/16/48` (proven: `make -n ci-top-tier` rc=0 prints `CARD_GIB=16` and `CARD_GIB=8`)
- [x] Split the stage into `ci-top-tier-card` (one card) and `ci-top-tier-serve-legs` (heavy legs, once) and make `ci-top-tier` loop the cards with the primary first (proven: `make -n ci-top-tier` rc=0, `make -n ci-top-tier CARDS=8` rc=0 shows only `CARD_GIB=8`)
- [x] Add `ci-top-tier-card` and `ci-top-tier-serve-legs` to the Makefile `.PHONY` roster (proven: `make -s check-wiring` rc=0, 485 make targets)
- [x] Give the `top-tier` job a `card: [16, 8]` axis and call `make ci-top-tier CARDS=${{ matrix.card }}` (proven: `make -s check-workflows` rc=0)
- [x] Derive `LLAMA_RAM_BYTES` from `CARD_GIB` in `test-top-tier-ci` and fail an unknown pin (proven: `make -n ci-top-tier CARDS=7` rc=0 prints `unknown CARD_GIB=7 - the pinned cards are 8, 16 and 48 GiB`)
- [x] Make the acceptance cases inherit the stage's pin instead of setting their own (proven: `pytest tests/test_top_tier_acceptance.py -m acceptance -q` runs inside the test container with `LLAMA_RAM_BYTES=17179869184` and `8589934592`)
- [x] Hold the axis in a test: `test_the_card_axis_is_pinned_and_reports_a_check_per_card_size` (proven: `pytest tests/test_ci_slow_rows.py tests/test_ci_images.py -q` rc=0, 87 passed)
- [x] Document the new targets in `docs/BOTS.md` and regenerate the index (proven: `make -s bots-targets-index` rc=0 then `make -s check-docs` rc=0)
- [x] Record the change in the wiki and the changes index (proven: `make -s wiki-index-build` rc=0 1234 pages, `make -s changes-index` rc=0 1237 fragments, `make -s check-wiki-index` rc=0, `make -s check-wiki-schema` rc=0)
- [x] Validate this change (proven: `NAME=ci-top-tier-card-cells make -s openspec-validate` rc=0)
