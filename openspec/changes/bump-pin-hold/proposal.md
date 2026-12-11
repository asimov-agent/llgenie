## Why

The engine-bump lane writes the newest upstream tag as the pin without consulting the hold a skill
already carries. For strata it proposed v0.2.28 while `tests/test_engine_pins_hold.py` locks the pin
below v0.2.24, so the lane's own unit run failed (issue #6546).

## What Changes

- The hold becomes data: `data/engine-pin-holds.json`, read through `scripts/engine_pin_holds.py`.
- `scripts/engine_bump.py::_resolve_tag` skips any tag the engine's hold forbids, so a held engine is
  bumped to the newest release the hold allows.
- `scripts/engine_bump_pr_body.py::render_body` states the hold in a held engine's PR body.
- `tests/test_engine_pins_hold.py` reads the same data instead of a private constant.

## Impact

Affected spec: `engine-bump`. Affected code: the two scripts above, one new module, one data file.
