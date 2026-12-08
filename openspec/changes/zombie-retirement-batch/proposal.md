## Why

`scripts/check_zero_job_pending.py` retires a confirmed-concluded phantom run by filing **one issue per run**. Measured 2026-12-08 on the board: 27 open issues (#6516-#6542) whose entire content is a single retirement marker for one run id, all produced by one scan. A board where every retirement is an issue makes real defects unreadable, and the same one-issue-per-thing shape is exactly what issue #2600 was filed to stop.

## What Changes

- **Retirements are batched into one issue per retirement class**, not one per run: the batch body carries every run's `<!-- zero-job-zombie-retired: run N -->` marker as a row in its `## Technical` section.
- **The batch issue is reused**: before filing, the monitor looks for the open issue carrying the `<!-- zero-job-retirement-batch -->` marker and appends only the runs not already recorded there.
- **Dedupe is unchanged in mechanism**: `zombie_retired_run_ids` still reads run markers from issue bodies (open or closed), so a run recorded in the batch is never re-filed, re-cancelled or forced RED.
- The 27 single-run retirement issues are closed as duplicates of the batch record (done on the board as part of this lane, tracked by issue #6547).

## Impact

- Affected specs: none existing (new capability `ci-queue-monitor`).
- Affected code: `scripts/check_zero_job_pending.py` (retirement path), `scripts/issue_body.py` (producer registration), `tests/test_check_zero_job_pending.py`, the `zero-job-monitor` workflow unchanged.
