# Proposal: superseded-head-dispatch-expiry

## Why

Issue #5053, measured 2026-12-03: 98 `engine-build` runs sit `pending` with `jobs: null`
(oldest created 2026-12-02T21:01:50Z, 15 hours old) across six head shas. Four of them belong to
heads that later pushes replaced — `453f9edbc4`/`e8676e4f27` (superseded by `7a9f9399f8`, PR #5048)
and `c45b707ff7`/`8de22dc66d` (superseded by `1586f70017`, PR #5013).

The trigger's concurrency group is keyed on PR number + head sha (issue #1831) with
`cancel-in-progress: false` (issue #1102), so a push to the same PR starts a NEW trigger run instead
of cancelling the old head's dispatches. Those dispatches are never expired by anything:

- the trigger keys on head sha, so the old head's dispatches are not in any group that a newer run
  would cancel;
- the zero-job watchdog (issues #1410, #1704, #5036) deliberately does NOT cancel a queued run
  behind a live holder in the same group — queueing is not a stall — and the retired-run class
  cannot be deleted (HTTP 403, issue #2600);
- each reopen/rebase cycle adds ~32 more dispatches (2 heads per PR times ~16 cells).

No lane has an expiry keyed on PR + head sha. The queue grows without bound, and a lane that
repeatedly reopened and rebased starves behind dispatches that will never execute.

## What Changes

- `scripts/engine_build_trigger.py` gains a superseded-head sweep that runs before the trigger
  joins the queue:
  - `_queued_producer_runs(repo, gh)` reads the `engine-build` workflow's OWN run list page by page
    (the same paging the #5044/#5045 fixes established) and keeps `queued` dispatches with their
    `head_sha`, `head_branch` and `created_at`;
  - `superseded_queued_runs(runs, branch, head_sha)` (pure, hermetic) selects the queued dispatches
    whose head branch is this PR's branch and whose head sha is NOT the head the trigger is running
    for — membership decided by PR/branch, never by queue position;
  - `expire_superseded_dispatches(repo, branch, head_sha, gh, dry)` cancels each of those runs
    (`gh run cancel`), classifies a refusal whose message says the run is already completed as
    `already-concluded` (the #2600 phantom class, not a failure), and returns the roster;
  - `check()` calls it after the branch is resolved and before the wave is dispatched, and prints
    the classification in its verdict (`expired N dispatch(es) queued for superseded head(s) of
    <branch>: ...`). In `--dry` the dispatches are named, never cancelled.
  - the head sha comes from `--head` (the workflow passes `HEAD=${{ github.event.pull_request.head.sha }}`)
    or, when unset, `git rev-parse HEAD` of the detached checkout.
- `.github/workflows/engine-build-pr-trigger.yml` passes `HEAD=` to `make engine-build-pr-trigger`,
  and `mk/engines.mk` forwards it as `--head`.
- `docs/BOTS.md` documents the expiry in the engine-build-pr-trigger entry.

## Impact

- Affected spec: `engine-build-trigger` (ADDED requirement: a producer dispatch queued for a
  superseded head is expired).
- Affected code: `scripts/engine_build_trigger.py`,
  `.github/workflows/engine-build-pr-trigger.yml`, `mk/engines.mk`,
  `tests/test_engine_build_trigger.py` (new cases in the existing suite).
- Affected lanes: `engine-build-pr-trigger` (CI, on a pin-bump PR). No new CI trigger is added —
  this is a behaviour change inside an existing lane, so `check-ci-discipline` is untouched.
- Issue: #5053 (parent: #5052, which measures the same queue but fixes the watchdog's clock).
