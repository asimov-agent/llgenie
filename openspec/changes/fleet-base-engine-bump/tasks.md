# Tasks: fleet-base-engine-bump

- [x] Move `DEFAULT_BASE`/`RUNTIME_BASE` to the newest upstream tags and write the live digests into `containers/base-pins.json` (proven: `make refresh-base-pins` rc=0, `make check-base-pins` rc=0)
- [x] Emit the distro-refresh layer in every generated engine Dockerfile, before its install layer (proven: `make generate-engine-params` "16 file(s) changed", `make check-engine-params` rc=0)
- [x] Apply the daily bump to every engine the plan reports as moved, holding strata below the release whose `--help` crashes (#5944) (proven: `make engine-bump-daily` rc=0; strata pin reverted to `v0.2.15`/`0a80d5e5`)
- [x] Add `scripts/registry_tag_gc.py` and the `make registry-tag-gc` seam (dry by default, `GC=1` deletes) (proven: `make registry-tag-gc` rc=0 — the dry run reports candidates and deletes none without `GC=1`)
- [x] Sweep the namespace the manifests name by default and scope each DELETE to the namespace the version came from (proven: `pytest tests/test_registry_tag_gc.py` rc=0)
- [x] Keep the GC seam a host-side action, never a workflow step (registry deletion is human-side, #746/#2914), and report the superseded tags it would prune (proven: `make check-wiring` rc=0 — no workflow references `registry-tag-gc`)
- [x] Never prune a cell whose committed replacement is not yet published, and name every such deferral in the report (issue #6166) (proven: `pytest tests/test_registry_tag_gc.py` rc=0 — 10 passed)
- [x] Add `make check-engine-distro-refresh` and put it in the CI unit sequence (proven: `scripts/ci_unit.py` lists the gate; `make check-engine-distro-refresh` rc=0)
- [x] Cover every spec scenario with a test that carries `# Given / # When / # Then` markers (proven: 13 scenarios, each with a `- **Test:**` line; 26 tests pass)
- [x] Record the landing in `agent-wiki/` and index it in `docs/changes.d/` (proven: `agent-wiki/2026-12-05-fleet-base-engine-bump.md`, `make changes-index` rc=0, `make check-docs` rc=0)
- [x] Prove, on this tree: `make lint`, `make check-docs`, `make check-wiring`, `make check-base-pins`, `make check-engine-params`, `make check-engine-distro-refresh`, `make skills-validate`, `make check-pr-closing`, `make check-pr-acceptance`, `make check-pr-commit-checkboxes`, `make openspec-validate NAME=fleet-base-engine-bump` — all rc=0
- [x] Prove the new seams against their own suites on this tree (proven: `pytest tests/test_engine_distro_refresh.py tests/test_registry_tag_gc.py tests/test_engine_pins_hold.py tests/test_base_pins.py tests/test_ci_unit_stage.py tests/test_issue_bot_gates.py tests/test_changes_index.py` rc=0, "52 passed")
