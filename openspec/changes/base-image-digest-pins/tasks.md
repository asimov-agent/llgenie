# Tasks

- [x] Write `scripts/base_pins.py`: resolve each `DEFAULT_BASE` ref's digest from its registry (GHCR direct, Docker Hub via the anonymous pull token) and commit the pins in `containers/base-pins.json` (proven: `make refresh-base-pins` rc=0 '4 pin(s) in containers/base-pins.json' at head 78dbad7cfd9ea67ea200352056cce7acfe4865b7)
- [x] Render the pin in the generated base Dockerfiles via `pin_base()` and regenerate them (proven: `make generate-engine-params` rc=0 '29 file(s) changed' at head 78dbad7cfd9ea67ea200352056cce7acfe4865b7)
- [x] Add `make refresh-base-pins` / `make check-base-pins` to `mk/engines.mk` and register the gate in `scripts/ci_unit.py` + `tests/test_ci_unit_stage.py` (proven: `make check-wiring` rc=0 at head 78dbad7cfd9ea67ea200352056cce7acfe4865b7)
- [x] Cover the seam with hermetic tests: pin moves the base tag, unpinned ref renders bare, malformed pin is refused, gate is red on a missing pin (proven: `pytest tests/test_base_pins.py -q` rc=0 '9 passed' at head 78dbad7cfd9ea67ea200352056cce7acfe4865b7)
- [x] Prove the gates before pushing: lint, openspec validate, docs, preflight (proven: `make lane-preflight` rc=0 'preflight: OK' at head 78dbad7cfd9ea67ea200352056cce7acfe4865b7)
