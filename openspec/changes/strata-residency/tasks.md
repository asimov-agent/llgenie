# Tasks: strata-residency (issue #5931)

- [x] Read the pinned engine's residency semantics (`engine/src/program/generate.cpp` at
  `v0.2.23`): `--resident-budget-gib N`, `--mmap-experts` (bare flag), `--vram-reserve-mib`
  (default 700, "no smaller automatic reserve", #496), `--kv-resident N` (min 20480 cells).
- [x] Derive the residency half in `scripts/context_policy.py::kv_placement`:
  `vram_reserve_mib`, `mmap_experts`, `kv_resident` beside the existing
  `resident_budget_gib`; `kv_line()` prints them (measured:
  `pytest tests/test_context_policy.py -q` rc=0, 38 passed).
- [x] Export the four decisions in `scripts/llgenie_serve.py` next to `LLGENIE_KV`, with a zero
  budget exporting nothing (measured: `grep -c 'os.environ\["LLGENIE_RESIDENT_BUDGET"\]'
  scripts/llgenie_serve.py` = 1).
- [x] Emit them from the Strata skill through the `:+` indirection and drop the
  `(operator-only)` marking from its hardware section.
- [x] Regenerate the params and prove the gate: `make -s generate-engine-params ENGINE=strata`
  rc=0 (1 file changed), `make -s check-engine-skill-flags` rc=0 ("23 documented flags, every one
  emitted or marked operator-only"), `make -s check-context-policy` rc=0.
- [x] Rewrite the flag-gate non-vacuity test so it proves drift by stripping an emission rather
  than an exemption (measured: `pytest tests/test_check_engine_skill_flags.py -q` rc=0).
- [x] Hermetic tests for every spec scenario: expert budget arithmetic, mmap rule, reserve raise
  for a card-resident cache, 20480-cell floor and the no-flag case, frozen indirection, serve
  exports (measured: `pytest tests/test_context_policy.py tests/test_check_engine_skill_flags.py
  tests/test_llgenie_serve.py -q` rc=0, 299 passed).
- [x] Documentation: `agent-wiki/2026-12-05-strata-residency-5931.md` + its
  `docs/changes.d/` row; `make -s changes-index` rc=0.
- [x] Gates before the push: `make -s lint`, `make -s openspec-validate NAME=strata-residency`,
  `make -s openspec-tasks-check`, `make -s lane-preflight`.
