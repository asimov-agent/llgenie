## Tasks

- [x] Add `data/engine-pin-holds.json` and `scripts/engine_pin_holds.py`, registered in `scripts/package-layers.json`.
- [x] Make `_resolve_tag` skip forbidden tags and `render_body` state the hold.
- [x] Point `tests/test_engine_pins_hold.py` at the data and add the producer and PR-body cases.
- [x] Isolate the fixture-engine bump test from the real hold.
- [x] Record the change in `agent-wiki/` with its `docs/changes.d/` row; run `make lane-preflight` and the targeted pytest modules green.
