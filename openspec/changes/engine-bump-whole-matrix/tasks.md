# Tasks: engine-bump-whole-matrix (issue #5875)

- [x] Add the `whole-matrix` job to `engine-bump.yml`, gated on `github.event_name == 'schedule'`
  (proven: make -s check-workflows rc=0)
- [x] Coalesce the sweep into ONE `engine-build.yml` dispatch with `push=true` and no narrowing
  (proven: pytest tests/test_engine_bump_whole_matrix.py rc=0, 7 passed)
- [x] Declare `actions: write` on the job and bound it with `timeout-minutes: 20`
  (proven: pytest tests/test_engine_bump_whole_matrix.py rc=0, 7 passed)
- [x] Prove the bump leg still builds only its own engine
  (proven: pytest tests/test_engine_bump_whole_matrix.py::test_the_lane_still_builds_only_the_bumped_engine rc=0)
- [x] `make check-workflows` passes with the new lane
  (proven: make -s check-workflows rc=0)
- [x] Write the docs trio (agent-wiki note + docs/changes.d row + CHANGES.md index)
  (proven: make -s check-docs rc=0)
