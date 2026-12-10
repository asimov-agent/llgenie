# Proposal: hf-throttle-timeout-748

## Why

`tests/test_hf_download_throttle.py` reddened `macos / unit` once with a 120 s `TimeoutExpired`
on a test whose subject is a 2 s wait (issue #748). Measured on this host at main `26cdf0058`:
the suite is NOT hermetic. `scripts/hf_download.py` calls `_resolve_expected_bytes`, a real
request to `huggingface.co` (30 s timeout), before its first attempt whenever no expected size is
given as argv[5]. Run five times, the 4-test file took 8 s on the runs where the lookup failed
fast and 61 s (two cases stalled to a 30 s budget with 0 attempts logged) on the runs where it hung.
The assertion was never the problem; the hidden network call was, and a 120 s budget turned it
into a failure that reads like a downloader regression.

## What Changes

- The test harness passes `FAKE_EXPECTED_BYTES` as the downloader's argv[5], which the script
  already honours, so the size lookup (the only network call) never runs.
- The child's budget is a named constant (`CHILD_BUDGET_SECONDS = 30`, ~15x the longest wait).
- A `TimeoutExpired` is reported as `STALLED CHILD, not a throttle regression`, naming elapsed
  seconds, the budget and the attempts the progress log recorded.
- The throttle assertions (`elapsed >= 2.0`, `retrying in 2s`, attempt counts) are unchanged.

## Not covered

No change to `scripts/hf_download.py`: its lookup is correct for real downloads.
