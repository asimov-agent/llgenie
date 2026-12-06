# Tasks

- [x] Add the stamp-verify step to both strata variants in `skills/engines/strata/SKILL.md`
- [x] Regenerate `containers/engines/params/strata.json` from the skill (`make generate-engine-params ENGINE=strata`) and confirm `make check-engine-params` is green
- [x] Implement `scripts/strata_build_stamp.py` with `report` and `check` commands
- [x] Wire `strata-stamp-report` and `check-strata-build-stamp` into `mk/gates.mk` and the `ci-unit` roster
- [x] Classify both targets in `scripts/issue_bot_gates.py` and register the module in `scripts/package-layers.json`
- [x] Write hermetic tests covering the four spec scenarios (7 tests)
- [x] Document the targets in `docs/BOTS.md` and record a dated `agent-wiki/` note with a `docs/changes.d/` fragment
- [x] Add the stamp rule to the engine lane's skill so the lane maintains it
- [x] Proven before push: `make check-strata-build-stamp` rc=0, `make strata-stamp-report` rc=0, `make check-engine-params` rc=0, `make check-docs` rc=0, `make check-wiring` rc=0, `make check-package-layers` rc=0, `make openspec-validate NAME=strata-build-stamp` rc=0
