# Proposal: trend-gate-ci-token

## Why

`ci-hf-live.yml`'s trend-freshness-gate step (added by PR #3962, issue #3700)
calls `make trend-freshness-gate`, whose filing leg shells out to `gh`. In CI,
`gh` is authenticated only when `GH_TOKEN` is in the step environment — every
other `gh`-calling step in this workflow sets it. The main run after #3962
merged shows the gap: the dedupe read exited 4 ("set the GH_TOKEN environment
variable"), the gate refused to file, exited 3, and the battery reddened with
no ticket (#4987).

## What Changes

- Add `env: GH_TOKEN: ${{ github.token }}` to the trend-freshness-gate step.
- Pin the requirement with a hermetic assertion in
  `tests/test_ci_hf_live_workflow.py` so removing the token reddens the unit
  battery.

## Out of Scope

- The drift data itself (the refresh lane re-renders the fixtures under its own
  issue); making ci-hf-live a PR check (it is a merge-to-main live battery by
  design, issues #1000/#1002).
