## ADDED Requirements

### Requirement: a PR-origin frozen run with no resolvable PR is reclaimed

The reaper MUST apply its unchanged grace and non-advancing threshold to runs whose event is `pull_request` or `pull_request_target`, and MUST collapse such a run when no open PR resolves its head.

#### Scenario: head deleted or PR closed

- GIVEN an `in_progress` PR run older than the grace whose `updated_at` is beyond the threshold
- WHEN no open PR resolves its head (deleted branch or closed/merged PR)
- THEN the reaper posts durable issue evidence and cancels/re-runs that run
- AND a push/schedule/dispatch run with the same shape is left alone

### Requirement: orphan evidence is durable and precedes the cancel

The reaper MUST post the run id, created and updated timestamps, head and "PR no longer resolvable" to an issue found by run-id search, or create an issue when none exists, before cancelling the orphan.

#### Scenario: no issue carries the run id

- GIVEN an orphan frozen run and no existing issue mentioning its id
- WHEN the reaper collapses it
- THEN an evidence issue is created before the cancel
- AND a second pass reuses that issue instead of creating a duplicate

### Requirement: an upstream-completed orphan is not rerun

When GitHub refuses the cancel of an orphan with "Cannot cancel a workflow run that is completed" — even while the runs list still reports `in_progress` — the reaper MUST record the retirement and MUST NOT launch a rerun.

#### Scenario: run 43096752585

- GIVEN the frozen orphan `43096752585` whose cancel API reports it completed
- WHEN the reaper processes it
- THEN evidence is posted to the existing issue
- AND no rerun is attempted and the reaper exits successfully
