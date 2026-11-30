# Tasks: acceptance-run-proof-measured-head-3357

- [x] 1. In the run-cited branch of `acceptance_verdict()` in `scripts/check_pr_acceptance.py`,
      select proof heads from the cited green runs' own `head_sha` and explicit `measured at` clauses
      only; a bare `head=`/`live_head=` label never satisfies the freshness test.
- [x] 2. Preserve the current-head and verified-ancestor green cases, the red-run refusal (#2288),
      unreadable and unfinished run handling, and leave the command+rc branch (PR #3394) untouched.
- [x] 3. Turn `test_tick_stale_proven_but_ref_names_the_live_head_is_clean` into a negative control
      that reds on the laundered marker, and add green controls for live-head, ancestor and explicit
      measured-at proof; prove the control fails against the pre-fix script.
- [x] 4. Add the dated `agent-wiki/` note + `docs/changes.d/` row + `CHANGES.md` index row, and run
      `openspec-validate`, `lane-preflight`, `test-unit`, `check-docs`, `check-wiring` with rc recorded.
