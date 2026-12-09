## Tasks

- [x] Add `declare_release_url_wheels` to `scripts/engine_pins.py`.
- [x] Call it from `bump` and register the `engine_bump -> engine_pins` layer edge.
- [x] Cover the moved, new and idempotent cases in `tests/test_engine_pins_declare.py`.
- [x] Record the change in `agent-wiki/` with its `docs/changes.d/` row; run `make lane-preflight` and the targeted pytest modules green.
