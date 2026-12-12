## Tasks

- [x] Read the live board and measure which gates redden the open lanes (30 PRs, 29 red; guard 26, scope 20, check-pr-acceptance 17, check-pr-closing 15)
- [x] Classify every `ci-unit` gate as PR-local or ambient in `scripts/gate_tiers.py`, with the scope derived from the gate's recipe and scripts
- [x] Make `make ci-unit` honour `GATE_TIER` and pass the tier from the pull-request lane in `.github/workflows/pipeline.yml`
- [x] Add `make check-gate-tiers`, `make gate-tiers-report` and `make main-freshness`, and classify the new gate in `scripts/issue_bot_gates.py`
- [x] Implement `scripts/reseat_proofs.py` and wire `make reseat-proofs`
- [x] Cover both modules with tests that run in the unit battery (`tests/test_gate_tiers.py`, `tests/test_reseat_proofs.py`) and update the roster pin in `tests/test_ci_unit_stage.py`
- [x] Document the tiers in `docs/BOTS.md`, add the dated fragment in `docs/changes.d/` and the record in `agent-wiki/`, and rebuild the graph and index
- [x] Run the gates that prove the change before pushing: `make -s check-gate-tiers`, `make -s gate-tiers-report`, `make -s check-workflows`, `make -s check-wiring`, `make -s check-docs`, `make -s lint`, `make -s check-package-layers`, `make -s check-import-roots`, `make -s check-proc-gate`, `make -s check-wiki-graph`, `make -s check-wiki-index`, `make -s check-wiki-schema`, `make -s openspec-validate NAME=ci-gate-tiers-and-self-healing-proofs`, `make lane-preflight`
