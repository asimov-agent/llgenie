# Tasks

- [x] Reproduce the refusal with the fake-`gh` harness: a cancelled run whose `rerun` prints `cannot be rerun; This workflow is already running` currently reddens the lane (proven: `pytest tests/test_ci_frozen_reaper.py -q -k refused` rc=1 on the pre-fix tree)
- [x] Classify the refusal inside `_cancel_and_rerun()`: "cannot be rerun" / "already running" defers, everything else raises (proven: `pytest tests/test_ci_frozen_reaper.py -q` rc=0, 13 passed)
- [x] Report the deferral in the summary so a green lane states what it actually did (collapsed vs deferred) (proven: assertion on `collapsed 0 frozen run(s); left 0 alone; 1 cancelled but rerun-deferred` rc=0)
- [x] Tests: refused rerun defers and exits 0; a different rerun error still raises; the #3142 completed-cancel path is unchanged (proven: `pytest tests/test_ci_frozen_reaper.py -q` rc=0, 13 passed)
- [x] `make ci-frozen-reaper DRY=1`, `make lint`, `make check-workflows` and `make openspec-validate NAME=reaper-rerun-refusal` are green on this tree (proven: each rc=0 on head `28282ddd8` base tree)
- [x] Docs trio (agent-wiki note, `docs/changes.d/` row, `make changes-index`) written and `make check-docs` green (proven: `make -s check-docs` rc=0)
