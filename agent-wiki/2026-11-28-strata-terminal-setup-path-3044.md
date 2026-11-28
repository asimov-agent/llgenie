# 2026-11-28 — Strata's model map is resolved at root or terminal/ (#3044)

## What was verified

- The scheduled `engine-bump` run 45242135444, job `bump-strata` (job id `137929500185`, head
  `19f22f6daf41`), failed in `make engine-bump (pin + derive + apply + regen)` with
  `FileNotFoundError: [Errno 2] No such file or directory: '/tmp/tmp874qra4g/strata/setup.py'`
  from `scripts/strata_models.py::load_setup` → `extract` → `main`.
- Strata moved its map from `<checkout>/setup.py` to `<checkout>/terminal/setup.py` at v0.2.16;
  the pre-fix tree hard-coded the root path in both `load_setup` and `vendor`, so every strata
  bump (which pins FIRST, then syncs at the new pin) died before opening a PR.
- Negative control: `docker run ... llgenie/test python -m pytest
  tests/test_strata_terminal_setup.py -q -p no:cacheprovider` fails 4/4 at base
  `c374a55671aa1311d8845451c1bd6a86401b7fef` with the logged `FileNotFoundError`, and passes 4/4
  on the fixed tree. The existing hermetic `make check-strata-models` stays green.
- The four `test_strata_download.py` pty tests fail identically on the untouched base in this
  container; that suite is deliberately excluded from `make test-unit` and owned by
  `make test-strata-live` (`tests/fixtures/unit-suite.json`), so it is not a regression.

## Decisions

- One resolver (`setup_path`) names both candidates and fails naming both when neither exists;
  the checkout root stays first so the committed v0.2.15 pin is byte-identical in behaviour.
- Sibling imports resolve from the directory holding the file that was read, with the checkout
  root as fallback; the vendor records that checkout-relative `source_path` but keeps the
  canonical flattened `setup.py`, so the #519 hermetic comparison text cannot drift.
- Nothing in the gate, the schedule, the pin policy or the bump producer was weakened.

## Status

Implemented for #3044; one atomic commit on `fix/3044-strata-terminal-setup-path`, ready for
review (never merged by this lane).
