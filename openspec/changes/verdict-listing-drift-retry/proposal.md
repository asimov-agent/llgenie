# ci-verdict re-walks a listing that drifts mid-walk before it calls it truncated

## Why

`scripts/ci_verdict.py` walks the Actions run listing for a branch (`branch_runs`, issue #1617) and the
head's check-run listing (`check_runs_of`, issue #2156), and refuses a listing whose pages together fall
short of `total_count`. That guard assumed a stable snapshot. GitHub's `total_count` is not stable while
the pages are being read: a branch that is actively landing pushes gains a run between page 1 and page 5.

Measured 2026-12-04 on `main`: two `ci-verdict` runs (47356884257 at 14:43:01Z, 47356841352 at
14:42:46Z) failed with the identical line

```
[ci-verdict] FAILED: could not reach a verdict — branch fix/engine-base-tags-internal-only reports 487 run(s) and the pages returned 486: a truncated listing cannot be a verdict
```

while minutes later the same branch's listing is whole and self-consistent (`total_count=490`, pages
100+100+100+100+90 = 490). Two of the three `ci-verdict` failures in the 14:00-14:45 UTC window were this
race. The consequence is not a warning: the judge exits 2, posts no check-run, `main` reads RED, and the
run-failure reactor files issues for a defect the diff never had.

## What changes

1. **Drift is not truncation.** When a walk ends with fewer rows than the `total_count` it read, `branch_runs`
   and `check_runs_of` re-walk the listing instead of refusing: up to three bounded walks, one second apart
   (the delay is `VERDICT_DRIFT_RETRY_DELAY`, so a test can drive it).
2. **The guard still binds.** Only after every walk falls short does the same `RuntimeError` naming
   `a truncated listing cannot be a verdict` fire, with the final attempt's numbers. A genuinely short
   listing is still never a verdict; the #1582/#1610/#2156 contract is preserved.
3. **The drift is visible.** A short walk prints `[ci-verdict] listing drift on branch <b>: pages delivered
   N of the reported T (attempt k); re-walking` so the CI log tells the operator what the verdict saw.

## Change-first

This change is the checklist of record for issue #5897. Capability: `ci-verdict-listing-drift`.
