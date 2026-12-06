# Tasks: bound a bump wave by the engine chain (#6178)

- [x] 1.1 Add `_engine_chains(cells, override)` so each cell knows the chain of publishes its own
      engine queues behind (proven: pytest tests/test_engine_build_trigger.py rc=0)
- [x] 1.2 Change `_fanout_bound` to `min(FANOUT_MAX_MINUTES, max(cell budget, chain))` and pass the
      chain at both call sites (dispatch loop and wave-reuse loop) (proven: pytest
      tests/test_engine_build_trigger.py rc=0)
- [x] 1.3 Raise `FANOUT_MAX_MINUTES` 240 → 340 and the trigger job's `timeout-minutes` 250 → 360, and
      assert in the test that the ceiling is below the job window (proven: pytest
      tests/test_engine_build_trigger.py rc=0)
- [x] 1.4 Print the engine-chain census in the `[fan-out]` line (count of chains, longest chain)
      (proven: pytest tests/test_engine_build_trigger.py rc=0)
- [x] 1.5 Write the spec delta for the modified fan-out requirement, every scenario with
      Given/When/Then and a `- **Test:**` line (proven: make openspec-validate
      NAME=engine-build-wave-chain-bound rc=0)
- [x] 1.6 Record the change: dated agent-wiki note plus its `docs/changes.d/` fragment, index
      regenerated (proven: make -s changes-index && make -s check-docs rc=0)
- [x] 1.7 Run the pre-flight gates on the tree before pushing (proven: make lane-preflight rc=0)
