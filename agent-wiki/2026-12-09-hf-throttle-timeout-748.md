# 2026-12-09 — the throttle test suite stops calling the Hub (#748)

## What was verified

- Cause, measured on this host at main `26cdf0058`: `scripts/hf_download.py` runs
  `_resolve_expected_bytes` (a real `huggingface.co` request, 30 s timeout) before its first
  attempt unless argv[5] names the size. `tests/test_hf_download_throttle.py` never did, so it was
  not hermetic. Five runs of the 4-test file: 8 s when the lookup failed fast, 61 s when it hung
  (two cases stalled to a 30 s test budget with 0 attempts logged).
- Fix: the harness passes `FAKE_EXPECTED_BYTES`; the child budget is the named
  `CHILD_BUDGET_SECONDS = 30`; a timeout fails as `STALLED CHILD, not a throttle regression`.
  After the fix five consecutive runs took 7.8-9.2 s and passed.
- Status: the issue's own proposal (shrink the 120 s budget) was necessary but not sufficient;
  the hidden network call was the root cause. The assertions on the Hub's named wait are unchanged.
- Spec: `openspec/changes/hf-throttle-timeout-748`.

Related: [[2026-10-16-hub-probe-retry.md]], [[2026-10-19-engine-smoke-throttle.md]].
