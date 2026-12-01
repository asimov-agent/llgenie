# 2026-12-02 — the trend-freshness gate step carries its gh token (#4987, PR #4988)

## What was verified

- After PR #3962 merged, the gate ran in a main `ci-hf-live` run and failed exactly as the
  contract predicts for a filing failure: the dedupe read exited 4 — `gh: To use GitHub CLI in
  a GitHub Actions workflow, set the GH_TOKEN environment variable` — the gate refused to file,
  exited 3, GNU Make flattened it to 2, and the battery reddened with no ticket.
- The step had no `env:` block; every other `gh`-calling step in the workflow (the guard at
  line 66 and the debounce-adjacent step at line 121) sets `GH_TOKEN: ${{ github.token }}`.
- Fix: the same env line on the gate step, with a comment naming #4987, pinned by
  `tests/test_ci_hf_live_workflow.py` — the test now fails if the step loses the token.
- Why main-only: `ci-hf-live` is the merge-to-main live battery (issues #1000/#1002) — push on
  main, twice-hourly schedule, dispatch; never a PR check. PR lanes stay tests-only (#2701),
  so a gate wiring bug like this can only surface on main — which is why the hermetic workflow
  test is the PR-side defence.

## Status

- OpenSpec change `trend-gate-ci-token` validates; gates run at the head before push.
- Next main run should file the deduped drift ticket instead of exiting 3.
