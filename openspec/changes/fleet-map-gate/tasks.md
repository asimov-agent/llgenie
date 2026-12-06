# Tasks

- [x] Derive the map from the tree only (manifest, instructions, `make -qp`, gates.mk, workflows, SOP table) — `scripts/fleet_map.py`, proven: `make fleet-map-report` rc=0 printing 13 lanes
- [x] Add `make fleet-map-report` (prints, exits 0) and `make check-fleet-map` (reddens) to `mk/gates.mk` — proven: `make -s check-fleet-map` rc=0
- [x] Wire both into `scripts/ci_unit.py` and classify them in `scripts/issue_bot_gates.py` — proven: `pytest tests/test_ci_unit_stage.py tests/test_issue_bot_gates.py` rc=0 (roster 65 targets)
- [x] Layer `scripts/fleet_map.py` in `scripts/package-layers.json` — proven: `make -s check-package-layers` rc=0 (217 modules, 5 groups, 0 cycles)
- [x] Tests that inject each failure — `tests/test_fleet_map.py` — proven: `pytest tests/test_fleet_map.py` rc=0 (7 cases: no-entry-point, clean tree, doc-cited target, ghost dispatch, prose-not-dispatch, handoff resolution, report-never-fails)
- [x] Give the business-analyst lane real entry points in its skill — proven: `make -s check-fleet-map` rc=0 with 13 lanes each owning a target
- [x] Document the two targets and record the change in the wiki corpus — proven: `make -s check-docs` rc=0 (441 user-facing targets documented), `make -s check-wiki-index` rc=0
- [x] Name the targets in the owning lane's skill — proven: `make -s check-agent-skills` rc=0 and `make -s check-agent-profiles-ratchet` rc=0
