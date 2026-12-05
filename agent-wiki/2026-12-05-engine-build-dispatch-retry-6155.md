# A throttled engine-build dispatch is retried, not reported as a missing variant (issue #6155)

## What was verified against the spec (`openspec/changes/engine-build-dispatch-retry/`)

- **The refusal class is measured, not assumed.** PR #6152's two trigger runs on 2026-12-05 died the
  same way: `gh run view 47561321590 --repo asimov-agent/llgenie --log | grep -c "rate limit exceeded
  for installation"` → 26, and run 47555277542 → 27. Every cell of the wave was refused in the same
  second by the Actions installation token, and the leg reported each one as `MISSING VARIANT`.
  The other recent trigger failures are genuine producer failures (run 47552049389: `strata cuda/rocm
  concluded completed/failure`), which is why the fix distinguishes the two instead of retrying blindly.
- **`_dispatch_cell` retries a rate-limit refusal within a bound.** `scripts/engine_build_trigger.py`
  gains `DISPATCH_RETRY_LIMIT = 3`, `DISPATCH_RETRY_DELAY = 15` (doubled per attempt: 15 s, then 30 s)
  and `RATE_LIMIT_RE`. Only a refusal whose text names a rate limit is retried; an invalid ref, an
  unknown input or a permission refusal is returned on the spot, exactly as before (issue #2089).
- **The attempts are visible.** A retried dispatch prints `[retry] engine=<e> arch=<a>: the dispatch
  was refused by a rate limit (attempt n/3)`; the failure line, when the bound is exhausted, ends with
  `after 3 dispatch attempt(s)`, so a throttle reads differently from a refusal.
- **Three tests pin the behaviour** in `tests/test_engine_build_trigger.py`:
  `test_a_rate_limited_dispatch_is_retried_until_the_run_appears` (one refusal, then success → the cell
  is dispatched twice and the leg exits 0), `test_a_non_rate_limit_refusal_is_not_retried` (exactly one
  attempt), and `test_the_retry_bound_is_finite_and_named_in_the_failure_line` (attempts == the bound,
  the bound printed). The fake-`gh` chef gained `dispatch_failures=N` and a `dispatch_attempts` counter.

## Key decisions

- Bounded, not open-ended: the trigger leg has a 250-minute job window, and 3 attempts per cell at
  15 s / 30 s is the smallest pause that clears a transient throttle without risking a stall.
- The retry lives in the trigger script, not in the workflow YAML — one code path, no dispatch loops
  outside the seam (the queue-pumping prohibition stays intact).

## Current status

`pytest tests/test_engine_build_trigger.py tests/test_engine_build_pr_trigger.py -q` → 61 passed, rc 0.
The fleet lane (#6152) still depends on this: until it merges, a throttled trigger run keeps that PR
red and its repinned images unpublished.
