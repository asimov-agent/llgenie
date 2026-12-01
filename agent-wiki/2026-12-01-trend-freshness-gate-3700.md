# 2026-12-01 — the trend-freshness gate owns its exit codes in Python (#3700, PR #3962)

## What was verified

- Measured cause: GNU Make wraps any recipe failure with exit 2 (reproduced with a one-line
  `false` recipe on GNU Make 4.4.1), while `scripts/trend_list_matrix.py --staleness` exits 1 on
  drift. The `ci-hf-live` step's `if [ "$rc" -eq 1 ]` ticketing branch was therefore unreachable:
  every live drift took the "unreadable read" path, reddened the job, and filed nothing
  (run 46753089757 / job 143021286240; the same shape repeats on every main run between re-pins).
- The contract now lives in one Python mode: `scripts/trend_staleness_issue.py gate` — exit 0
  fresh or drift-ticketed, 2 only when the read could not run, 3 when the drift is named but the
  issue did not land. The workflow step is a single `make trend-freshness-gate` call.
- Live rehearsal at this head: `make -s trend-freshness-gate DRY=1` named the 2 drifted cells
  (cuda/48/32, rocm/48/32, DeepSeek-V4-Flash 77 GB -> 57 GB), rendered the deduped ticket, and
  exited 0 — the drift is forgiven, not loud.
- Pinned by tests: `tests/test_trend_staleness_issue.py` (gate files the ticket, reads live
  exactly once, fresh exits 0, unreadable exits 2, filing failure exits 3, already-open marker
  stays green) and `tests/test_ci_hf_live_workflow.py` (the step calls the gate target and the
  dead `rc == 1` branch may never return).

## Key decisions

- Do not "fix" make's exit code — make's wrapping is POSIX behaviour. Move the decision out of
  bash entirely (AGENTS.md: one code path, business logic in Python).
- `check-trend-list-fresh` stays untouched for local/manual reads; only the CI battery step
  switches to the gate.

## Status

Issue #3700 filed; OpenSpec change `trend-freshness-gate` validated; implementation on
`feat/trend-freshness-gate`.
