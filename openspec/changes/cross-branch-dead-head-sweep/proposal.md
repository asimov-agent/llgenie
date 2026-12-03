# Proposal: cross-branch-dead-head-sweep

## Why

Issue #5055, measured 2026-12-03: the `engine-build` workflow carries 98 runs that are
`pending`/`queued` with zero instantiated jobs. Seventy-two of them belong to heads that a later push
superseded — `453f9edbc4` (22) and `7a9f9399f8` (19) on `fix/engine-base-tags-internal-only` (live
head `c6ab46b688ce`), and `e8676e4f27` (18), `c45b707ff7` (12), `8de22dc66d` (1) on
`fix/base-image-digest-pins` (live head `1586f700173b`). Only 26 queued dispatches belong to live
heads. Every `push=true` dispatch joins the ONE
`engine-build-push` FIFO group (issue #917), so the group's queue depth is what starves a lane: the
eight dispatches for the then-live head `c6ab46b688ce` created between 13:13:28Z and 13:18:03Z all
concluded `failure` in ~2 seconds with `jobs: null` and `started_at: null` — GitHub rejected them
against a saturated group, and the fan-out never ran.

The expiry in PR #5056 (`scripts/engine_build_trigger.py::superseded_queued_runs`) is a *trigger*
fix: it can only expire dispatches queued by dead heads **of the branch that trigger is acting on**.
A PR that stops pushing has no trigger run to expire its own residue, and the zero-job watchdog
(issues #1410, #1704, #5036) deliberately does not cancel a run queued behind a live holder. The
dead-head backlog therefore has no owner.

## What Changes

- `scripts/check_zero_job_pending.py` gains a cross-branch sweep that runs on its own clock
  (issue #5052, PR #5054):
  - `open_pr_head_shas(repo)` reads the live head sha of every open pull request
    (`gh pr list --state open --json headRefName,headRefOid`);
  - `dead_head_roster(repo, workflow, pages)` walks the producer workflow's own run pages and keeps
    rows whose head branch has an open PR whose live head sha differs from the row's head sha —
    membership decided by PR/branch, never by queue position;
  - `dead_head_rows(rows, live_heads)` is the pure predicate, hermetic in tests;
  - `sweep_dead_heads(repo, rows)` cancels each dead dispatch through the existing
    `cancel_stranded` path — which re-reads the run's jobs first, so a dead-head dispatch that
    actually got a runner is skipped, never killed — and classifies a "run is already completed"
    refusal as `already-concluded` rather than a failure;
  - `--sweep-dead-heads` (Makefile knob `SWEEP=1`) runs the sweep, prints the roster (run, branch,
    dead head, live head, action), and returns non-zero only when a cancel failed.
- `.github/workflows/zero-job-pending.yml` calls the lane with `SWEEP=1`, so the sweep rides the
  watchdog clock rather than a new trigger (issue #2701: no new scheduled lane).
- `docs/BOTS.md` documents the sweep in the zero-job-pending entry.

## Impact

- Affected spec: `zero-job-pending` (ADDED requirement: a dispatch queued for a superseded head of
  any open PR branch is expired on the watchdog clock).
- Affected code: `scripts/check_zero_job_pending.py`, `mk/bots.mk`,
  `.github/workflows/zero-job-pending.yml`, `tests/test_check_zero_job_pending.py`.
- Affected lanes: `zero-job-pending` (already scheduled by PR #5054). No new trigger, so
  `check-ci-discipline` is untouched.
- Related: #5053/#5056 (same rule, trigger-scoped); this change is the repo-wide sweep that reaches
  branches whose trigger never runs again.
- Issue: #5055 (parent #5053, clock parent #5052).
