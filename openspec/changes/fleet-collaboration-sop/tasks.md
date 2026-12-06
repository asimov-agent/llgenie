## Tasks

- [x] Write `docs/FLEET-SOP.md` with the six sections in pipeline order and a `Measured <date> against <sha>` line (proven: `make fleet-sop-report` rc=0 reporting "6 section(s), 13 lane row(s), 55 make target(s) cited")
- [x] Implement `scripts/fleet_sop.py`: section order, lane coverage against `agents/manifest.json`, cited-target existence, link resolution, reference-document reach (proven: `make check-fleet-sop` rc=0 on the shipped tree)
- [x] Wire `make fleet-sop-report` (prints, exits 0) and `make check-fleet-sop` (fails RED) in `mk/gates.mk` with `##` help lines and `.PHONY` (proven: `make fleet-sop-report` rc=0, `make check-fleet-sop` rc=0; the RED path is proven by `tests/test_fleet_sop.py`)
- [x] Join the check to `make ci-unit` after `make check-architecture-census` and classify both in `scripts/issue_bot_gates.py` (proven: `python3 scripts/ci_unit.py --dry-run` lists 61 commands rc=0)
- [x] Prove the gate both ways in `tests/test_fleet_sop.py` and pin the sequence in `tests/test_ci_unit_stage.py` (proven: `docker run --rm llgenie/test:latest python -m pytest tests/test_fleet_sop.py tests/test_ci_unit_stage.py tests/test_issue_bot_gates.py` → "28 passed in 0.41s", rc=0)
- [x] Link the SOP from `README.md`, `docs/ARCHITECTURE.md`, `docs/BOTS.md` and `docs/BOT-FLEET.md`, and regenerate the BOTS target table (proven: `make -s bots-targets-index` rc=0 then `make -s check-docs` rc=0)
- [x] Place `fleet_sop` in the scripts layering roster (proven: `make -s check-package-layers` rc=0 — "214 modules in 5 groups, 99 cross-group edges all stated, 0 cycles")
- [x] Record the change in `agent-wiki/` and `docs/changes.d/`, and render `CHANGES.md` (proven: `make -s changes-index` rc=0 — "wrote CHANGES.md from 1225 fragment(s)")
- [x] Verify the lane locally: `make lint`, `make check-docs`, `make check-wiring`, `make check-package-layers`, `make openspec-validate NAME=fleet-collaboration-sop` all exit 0 (proven: each rc=0, observed 2026-12-06)
