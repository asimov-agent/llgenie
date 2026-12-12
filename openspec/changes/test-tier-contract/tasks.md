# Tasks: test-tier-contract (issue #6569)

- [x] Write `scripts/container_stub.py`: `stub_runtime()` writes the `docker` shim, `calls()` reads
      the recorded argv (spec: "The stub seam shall be the single stand-in for the runtime")
- [x] Write `scripts/test_tiers.py` with `check` and `report`: AST scan of the unit tier, the
      integration wiring rule, the unit-job rule, the build-before-smoke ordering, the live-target
      check and the documentation check
- [x] Add `make check-test-tiers` and `make test-tiers-report` to `mk/gates.mk` with `.PHONY`
      entries
- [x] Run the new gate and its report; confirm the census matches the issue's measured numbers
- [x] Add `tests/test_test_tiers.py`: fixture-tree tests that prove the gate catches an unstubbed
      daemon exec, ignores recipe prose, catches an integration target unwired from the lane,
      catches an engine target in `scripts/ci_unit.py`, catches a smoke before its build, catches a
      dangling live target, and exercises the shim's argv log and manifest digest
- [x] Wire the gate into the pipeline: add `make check-test-tiers` to `scripts/ci_unit.py` and
      classify it in `scripts/issue_bot_gates.py` (FAST or DEFERRED, never neither)
- [x] Register `test_tiers` and `container_stub` in `scripts/package-layers.json` and index the
      targets in `docs/BOTS.md` via `make bots-targets-index`
- [x] Write the `## The test tiers` section in AGENTS.md (unit tier: stub the daemon, keep external
      reads and HF downloads real; integration tier: engine build + CLI smoke, real, engine lane only;
      live tier: the roster exclusions)
- [x] Name `make check-test-tiers` in `agents/llgenie-tester/SOUL.md` and
      `agents/llgenie-ci-pipelines-maintainer/SOUL.md` and in the tester's skill
- [x] Add the dated `agent-wiki/` record and the `docs/changes.d` fragment
- [x] Verify before push: `make lint`, `make check-workflows`, `make check-wiring`,
      `make check-docs`, `make check-agent-skills`, `make openspec-validate NAME=test-tier-contract`,
      `make check-test-tiers`, `make test-tiers-report`, `make test-unit`
