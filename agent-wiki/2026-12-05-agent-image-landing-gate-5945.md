# The landing record proves the agent-image lane ran (issue #5945)

## What was verified against the spec (`openspec/changes/agent-image-landing-gate/`)

- **The lane is a third, conditional read in `make post-merge-live-check`.**
  `scripts/post_merge_live_check.py` gains `AGENT_LANE = "publish-agent-image.yml"`,
  `wiring_paths()`, `wiring_landing()` and `lane_verdict()`. It is not added to `BATTERIES`:
  a landing that touched no wiring path owes no publish, so the lane is vacuously green
  (`tests/test_post_merge_live_check.py::test_the_agent_lane_is_conditional_and_not_a_battery`).
- **The wiring set is derived, never transcribed.** `wiring_paths()` is built from
  `ci_images.IMAGES["agent"]` and `ci_images.IMAGES["test"]` — the very inputs `tag("agent")`
  hashes — while `test_the_gate_reads_the_same_wiring_set_the_publish_filter_filters_on`
  cross-checks every expanded input against the workflow's `paths` globs, so the trigger filter
  and the gate's notion of "wiring" cannot disagree.
- **The publish run must measure the landing.** `lane_verdict()` takes the newest landing that
  touched a wiring path and requires the newest lane run on `main` to have concluded `success` at
  a head that is that landing or a descendant of it. Three measured cases are locked by tests:
  no run at all → red naming the landing and the human dispatch (#2935); a run whose head predates
  the landing → red naming both shas; a run concluded `failure` → red, not pending
  (`test_a_failed_publish_run_is_red_not_pending`). A run still in flight → exit 3, not a red run
  (`test_an_in_flight_publish_lane_is_pending_not_red`), the same pending rule issue #5886 set for
  a cancelled battery.
- **A red lane means NOT DONE.** `main()` exits 1 when the lane is red, exits 3 when it is pending,
  and `--no-lane` skips the read without weakening the batteries
  (`test_the_lane_read_can_be_skipped_without_touching_the_batteries`).

## Measured on the live repo (2026-12-05, at `ee7dfb29d8` = origin/main)

```
post-merge-live-check: lane publish-agent-image.yml run=46387492045 conclusion=success state=red
  head=483b38d29742 wiring=fadb7c4f23e9 note=run 46387492045 measured head 483b38d29742,
  which predates the wiring landing fadb7c4f23e9 — the published :latest is not this tree's agent
  wiring (issue #5945)
```

This is exactly the state issue #5945 was filed about: the newest `publish-agent-image.yml` run is
a 2026-11-30 dispatch at `483b38d29742`, while the agent wiring last moved at `fadb7c4f23e9`, and
`make agent-image-source-check` reports `STALE — the image labels its source 8262097c42cd, this
checkout hashes to 81cf9971d8a2`. The gate now makes that unprovable instead of invisible.

## Key decisions

- Reuse the landing record rather than invent a second checker, so one command certifies a landing.
- Derive the wiring set from `scripts/ci_images.py` so a gate and a YAML filter can never drift.
- Keep the lane conditional: the batteries are always owed; the publish is owed only by the merges
  that changed the agent.

## Status

Implemented on `feat/agent-image-landing-gate`; `pytest tests/test_post_merge_live_check.py` green
(26 passed) and `make -s post-merge-live-check` exits 1 with the lane line above, which is the
correct verdict for the current main tip. The lane's own green outcome needs the human dispatch
(#2935) or the trigger to fire — the gate does not dispatch it.
