# force-issue-label-scope-3185

Issue: [#3185](https://github.com/asimov-agent/llgenie/issues/3185)

## Why

`.github/workflows/issue-bot.yml` fires on **every** `issues: labeled` event and sets
`FORCE_ISSUE: ${{ github.event.issue.number || inputs.issue_number || '' }}`. The workflow's own comments say
the label trigger is the explicit `agent:implement` ask, but the implementation pins `FORCE_ISSUE` for an
incidental label (`agent:refined`, `blocked`, a lane label) too. At the 3/day cap a forced call fails loudly
(#3116 contract b), which attaches a red `implement` check-run to `main`; the run-failure reactor then files
a tracker for that red, and filing the tracker adds another label, which fires issue-bot again. Measured at
`origin/main` `12d4f1ce227eb991ec933764c5a83156619bce08`: runs 46217855377/46217855276 (forced #3179 from
`agent:refined`+`blocked` labels) and 46218711290/46218739468/46218753169 (trackers #3181/#3182/#3183),
each `forced issue #N was dropped by the daily cap (action=cap, 3/3)`.

## What Changes

- Scope `FORCE_ISSUE` in `.github/workflows/issue-bot.yml` to exactly the two documented explicit
  triggers: a `workflow_dispatch` with a non-empty `inputs.issue_number`, and an `issues` `labeled` event
  whose `github.event.label.name` is `agent:implement`. Every other label event yields an empty
  `FORCE_ISSUE`, so the dispatcher takes its normal cap/pick path (green when there is nothing to pick).
- Add a negative-control test that evaluates the real workflow expression for all four event shapes:
  an unrelated label must not force-dispatch, while the `agent:implement` label and an owner-supplied
  dispatch number still do. The test fails on the pre-fix expression and passes on the fix.
- Keep #3116's loud cap failure for a genuine forced call, keep the `blocked` guard (#3121), and keep the
  dispatch form optional (issue #472); no trigger, gate threshold or guard is weakened.

## Impact

- Affected specs: `issue-bot-trigger` (ADDED requirement: `FORCE_ISSUE` is derived only from explicit
  triggers).
- Affected code: `.github/workflows/issue-bot.yml` (dispatch-step env), a test module under `tests/`.
- Affected docs: `agent-wiki/2026-11-29-force-issue-label-scope-3185.md` and the matching
  `docs/changes.d/` fragment (rendered `CHANGES.md` via `make changes-index`), in the same commit.

## Not covered

- #3181, #3182 and #3183 are reactor trackers of this same class: fixing the root cause retires them;
  no separate PR is opened for each tracker.
- No workflow file's trigger list is widened and no daily cap is changed.
