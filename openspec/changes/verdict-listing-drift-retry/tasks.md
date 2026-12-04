# Tasks: verdict-listing-drift-retry

- [x] Root-cause the MAIN-RED verdict refusal: runs 47356884257 and 47356841352 both read
      `reports 487 run(s) and the pages returned 486` on `fix/engine-base-tags-internal-only`, while a
      re-probe of the same branch is whole (`total_count=490`, 100+100+100+100+90) — a snapshot race,
      not truncation (issue #5897)
- [x] `branch_runs` walks one snapshot, then re-walks a shortfall up to `DRIFT_RETRIES` (3,
      `VERDICT_DRIFT_RETRIES`) spaced by `DRIFT_RETRY_DELAY` (1.0 s, `VERDICT_DRIFT_RETRY_DELAY`) before
      refusing — proven: `pytest tests/test_ci_verdict.py -q` rc=0, 72 passed
- [x] `check_runs_of` gets the same bounded re-walk — proven:
      `test_a_check_run_listing_that_drifts_mid_walk_is_re_walked` in the same run, rc=0
- [x] The #1582/#1610/#2156 guard still binds on a genuine shortfall, with the unchanged wording —
      proven: `test_a_genuinely_short_run_listing_is_refused_after_the_bounded_re_walks`, rc=0
- [x] The re-walk is bounded, so a verdict never loops on a permanently drifting listing — proven:
      `test_the_drift_re_walk_is_bounded_so_a_verdict_never_loops`, rc=0
- [x] The drift is visible in the CI log (`listing drift … re-walking`) — proven: the drift test
      asserts the line through `capsys`, rc=0
- [x] Negative control: with `VERDICT_DRIFT_RETRIES=1` the drift fixtures are refused exactly as CI
      did before the fix — proven: rc=1, 2 failed
- [x] The OpenSpec change validates — proven: `make openspec-validate NAME=verdict-listing-drift-retry`
      rc=0 ("Change 'verdict-listing-drift-retry' is valid")
- [x] `make lint` clean — proven rc=0
- [x] Docs trio lands (agent-wiki note, matching `docs/changes.d` row, regenerated CHANGES.md) —
      proven: `make changes-index` + `make check-docs` rc=0
- [x] Pre-push proofs: `make lane-preflight` reports `preflight: OK` and the full unit battery
      (`make test-unit`) is green at the pushed head — proven, rc=0
