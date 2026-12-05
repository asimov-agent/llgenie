# 2026-12-05 sole-vehicle-body-live-runs (issue #3476)

Verified against the OpenSpec change `sole-vehicle-body-live-runs`:

- `scripts/check_pr_acceptance.py`: the #2288 live-run judgement is now a shared helper
  `_run_citation_findings`; the sole-vehicle `body` subcommand passes a live
  `run_lookup`/`job_lookup` seam and the resolved `--rev` head into
  `pr_body_acceptance_findings`, so a canonical `run=<id>` tick in a PR body with no
  linked issue is judged exactly like an issue-side tick.
- Decisions: the body gate keeps `prose=False` provability screening (prose-only ticks
  stay out of the live path); `acceptance_head_flag.py`'s run-id-only SKIP stays
  out-of-scope and is documented as such, with the live body gate as the enforcing path.
- Tests: 6 new controls in `tests/test_check_pr_acceptance.py` (failed run reds,
  green-at-head greens, non-ancestor green run reds, unreadable reds, unfinished is
  non-blocking, CLI wiring both ways). `pytest tests/test_check_pr_acceptance.py -q`
  → 109 passed, rc=0.

Status: PR opened from `feat/self-vehicle-live-judgement`; the #3375 citation correction
and the next-canonical-main audit are filed as separate linked issues (Not covered).
