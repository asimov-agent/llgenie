# Tasks: agent-image-lane-firing

- [x] Add the `workflow_run` trigger (main pipeline `CI`, `main`, `types: [completed]`) to
      `.github/workflows/publish-agent-image.yml` — pinned by
      `tests/test_ci_images.py::test_agent_publish_fires_on_every_landing_of_the_main_pipeline`
- [x] Keep the path-filtered push trigger and the `workflow_dispatch` override intact — pinned by
      `test_agent_publish_triggers_on_a_merge_to_main` and
      `test_agent_publish_is_clocked_by_nothing_and_keeps_the_dispatch_override`
- [x] State the firing surface in the lane's header comment — pinned by
      `test_the_header_names_every_trigger_the_lane_carries`
- [x] Gate the jobs on a successful upstream run so a failed landing does not publish — pinned by
      `test_the_guard_still_precedes_a_landing_fired_publish`
- [x] Write the tests that pin the firing surface and the deferral — 5 new,
      `pytest tests/test_ci_images.py -q` rc=0
- [x] Record the dated note in `agent-wiki/` and index it in `docs/changes.d/` + `CHANGES.md` —
      `make -s check-docs` rc=0, `make -s changes-index` wrote 1222 fragments
- [x] Mirror the goal in issue #6153 (issue body == proposal == code) — the six-section body,
      the measured root cause and the AC set are rewritten in the same batch as this commit
- [x] Verify locally before pushing: `make lint` rc=0, `make check-workflows` rc=0,
      `make check-wiring` rc=0, `make check-docs` rc=0, `make openspec-validate
      NAME=agent-image-lane-firing` rc=0, the targeted pytest suite rc=0
