# Zero-job-pending monitor now reads the `pending` status (#5036, PR #5038)

## What was measured

`make check-zero-job-pending` opens with "Flag a dispatched run that instantiates ZERO jobs and sits
`pending` far too long" (issue #1410), but its candidate scan fetched only two statuses:

```python
for status in ("queued", "in_progress"):   # scripts/check_zero_job_pending.py:155
```

Measured 2026-12-03 at `origin/main` head `9ba8435c723f`:

- `gh run list --repo asimov-agent/llgenie --status queued --limit 100` → **2** rows
- `gh run list --repo asimov-agent/llgenie --status pending --limit 100` → **40** rows, of which 21 are
  `engine-build` dispatches for PR #5013's head `e8676e4f27a2`, created 2026-12-02T21:00:53Z through
  2026-12-03T00:02:53Z (up to 6.3 h old), each with an empty `jobs` array
- the gate printed `no run has been pending/queued longer than 30 minutes with zero jobs`, rc=0

GitHub spells a dispatch that has not started `pending`, not `queued`, so the monitor never fetched the
rows it exists to name.

## The decision

Widen the fetch to `queued`, `pending` and `in_progress` — the `seen` set keyed on `databaseId` already
dedupes a run surfaced by more than one filter, so no run is classified twice and its jobs are read
once. The #1704 discriminator (a zero-job row whose `(workflow, branch)` pair is held by an
`in_progress` sibling is queue-behind, not stranded) was extended to `pending` as well, so the widened
scan does not turn a legitimately serialised queue into a false alarm.

## Current status

Live re-run of `make -s check-zero-job-pending` at this head stays rc=0: the 42 `pending`
`engine-build` dispatches all sit on `fix/base-image-digest-pins`, which has an `in_progress` sibling
(run 46957946227, started 2026-12-02T19:57:48Z), so they are classified queue-behind — the correct
verdict. The change is coverage, not a new alarm: a `pending` zero-job run with no sibling is now named
where before it was invisible. `tests/test_check_zero_job_pending.py` carries both arms: pending with a
free group is flagged (rc=1), pending behind a sibling is not, and a run reported by two filters
appears once.

Out of scope: `scripts/queued_run_alarm.py` scans JOB ROWS and has its own status vocabulary; whether
it needs the same widening is a separate measurement with its own issue.
