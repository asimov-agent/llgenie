---
type: record
date: 2026-12-09
issue: 6546
status: reviewed
---

# The engine-bump producer consults a per-engine pin hold (issue #6546)

## What was verified against the spec

`openspec/changes/bump-pin-hold/specs/engine-bump/spec.md` requires the producer to honour
`data/engine-pin-holds.json` before it writes a pin, and a held engine's bump PR body to state the
hold. Three scenarios are mirrored by tests in `tests/test_engine_pins_hold.py`: a held engine stops
below the hold, the PR body names it, and the committed strata pin respects it.

## Key decision

The hold was a constant inside one test (`STRATA_HELP_CRASH_FROM`, issue #5944). It is now data read
by `scripts/engine_pin_holds.py`, so the producer (`_resolve_tag`), the PR body (`render_body`) and
the test cannot disagree. A held engine bumps to the newest release the hold allows instead of
proposing a pin its own tests reject (the strata v0.2.28 proposal that failed unit run 47978166416).

## Current status

Implemented on `feat/bump-pin-hold-6546`; the fixture-engine bump test is isolated from the real
hold with an empty holds file.
