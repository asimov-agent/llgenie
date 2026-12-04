# ci-verdict re-walks a listing that drifts mid-walk (issue #5897)

## What was wrong

`scripts/ci_verdict.py` walks the Actions run listing for a branch (`branch_runs`, #1617) and the head's
check-run listing (`check_runs_of`, #2156), and refuses a listing whose pages fall short of the
`total_count` it read. `total_count` is read per page, so it is a snapshot that moves while the walk is
in progress. Measured 2026-12-04 on `main`: two `ci-verdict` runs (47356884257, 47356841352) both judged
the `fix/engine-base-tags-internal-only` lane and both died on

```
[ci-verdict] FAILED: could not reach a verdict — branch fix/engine-base-tags-internal-only reports 487 run(s) and the pages returned 486: a truncated listing cannot be a verdict
```

Minutes later the same branch's listing is whole and self-consistent: `total_count=490`, pages
100+100+100+100+90 = 490. A walk ending one row short of a total it never had the chance to read is a
race, not truncation — and a verdict that cannot be reached posts no check-run, so `main` reads RED.

## What the change does

- `branch_runs` and `check_runs_of` each split into one snapshot walk (`_walk_branch_runs`,
  `_walk_check_runs`) and a bounded retry loop.
- A walk that ends short of its own `total_count` prints
  `[ci-verdict] listing drift on branch <b>: the pages delivered N of the reported T (attempt k); re-walking`
  and walks again — `DRIFT_RETRIES` (3, `VERDICT_DRIFT_RETRIES` overrides) times, `DRIFT_RETRY_DELAY`
  (1.0 s, `VERDICT_DRIFT_RETRY_DELAY` overrides) apart.
- The refusal is unchanged in wording and still fires when EVERY walk falls short, so the
  #1582/#1610/#2156 contract — a truncated listing is never a verdict — is intact.

## Verified against the spec

`openspec/changes/verdict-listing-drift-retry` (capability `ci-verdict-listing-drift`), validated with
`make openspec-validate NAME=verdict-listing-drift-retry`.

- A run listing that drifts mid-walk reaches a verdict: `test_a_run_listing_that_drifts_mid_walk_is_re_walked_not_refused`
- A genuinely short listing is still refused after the re-walks, naming the last attempt's numbers:
  `test_a_genuinely_short_run_listing_is_refused_after_the_bounded_re_walks`
- The re-walk is bounded so a verdict never loops: `test_the_drift_re_walk_is_bounded_so_a_verdict_never_loops`
- The head's check-run listing gets the same tolerance: `test_a_check_run_listing_that_drifts_mid_walk_is_re_walked`

`pytest tests/test_ci_verdict.py -q` → **72 passed in 6.92s** (68 before, +4). Negative control:
`VERDICT_DRIFT_RETRIES=1 pytest tests/test_ci_verdict.py -q -k drifts_mid_walk` → 2 failed (rc=1), i.e.
without the re-walk the drift fixture is refused exactly as CI did.

## Status

Issue #5897; branch `fix/verdict-listing-drift-retry`.
