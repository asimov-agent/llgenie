# The merge that changes the agent wiring publishes the agent image (issue #5915)

## What was verified against the spec (`openspec/changes/agent-image-post-merge-publish/`)

- **The lane now reacts to the merge.** `.github/workflows/publish-agent-image.yml` declares
  `on: push: branches: ["main"]` with a `paths` filter, next to the surviving
  `workflow_dispatch` override (issue #2935). `tests/test_ci_images.py::test_agent_publish_triggers_on_a_merge_to_main`
  locks the trigger and the header wording.
- **The filter is the tag's own inputs, checked against the script.**
  `test_agent_publish_paths_are_exactly_the_agent_tag_inputs` computes
  `ci_images.inputs("agent")` for the live tree and requires every relative path to be matched by a
  filter entry, and rejects a `**` catch-all — so the filter cannot drift from what actually changes
  `tag("agent")`. `test_an_unrelated_merge_is_outside_the_agent_publish_filter` proves a merge of
  `README.md`, `mk/gates.mk`, `data/unsupported-engines.json` and friends matches nothing.
- **The base is published before the agent build.** The agent tag hashes `tag("test")`, and a merge
  triggers this lane and `ci.yml`'s `ci-images` job in parallel, so the lane runs
  `make publish-ci-images` (idempotent — `publish()` reports "already published" and does nothing)
  between the credential pre-flight and `make publish-agent-image`.
  `test_the_publish_lane_builds_on_a_base_it_publishes_first` pins that order.
- **The privilege model is unchanged.** `test_the_guard_still_precedes_a_merge_triggered_publish`
  reads the guard env (`github.actor`, `github.triggering_actor`) and asserts `publish` needs
  `guard` and the workflow still carries `permissions.packages: write` (issue #335/#413).
- `scripts/check_ci_discipline.py`'s `AGENT_LANES` entry for the lane stops saying
  "on-demand dispatch only" and names the merge trigger; `check-ci-discipline` is green with it.

## Live census

`make agent-image-source-check` at the branch head `bfe6ad79d`: **rc 2**, "the image labels its
source `8262097c42cd`, this checkout hashes to `81cf9971d8a2`" — the drift the issue describes, still
live because no merge has published since 2026-11-30 (last publish run 46387492045, main `483b38d29`).
`make check-workflows`, `make check-ci-discipline`, `make check-wiring`, `make lint` and
`make openspec-validate NAME=agent-image-post-merge-publish` all exit 0 at the head; the
`test_ci_images.py` + `test_dispatch_forms.py` battery is 100 passed.

## Decisions

- The publish stays in `publish-agent-image.yml`, not in `ci.yml`: `check-ci-discipline`'s
  `TESTS_ONLY_PIPELINES` forbids an agent-image job in the main pipeline (issue #2701), so the lane
  is triggered *by* the merge rather than hosted *in* it.
- No new scheduling clock is added — the merge push is the trigger, which keeps the lane outside the
  `SCHEDULE_ALLOW` question entirely (issue #2701).
- The base-publish step is the same `scripts/ci_images.py publish` path, not a second implementation:
  one script, one credential, idempotent by hash (issue #117).
