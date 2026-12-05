# Tasks: guard-permission-retry

- [x] Measure the guard reds from the live lane: `gh api repos/asimov-agent/llgenie/commits/eedbedb45d92f17159ecf3a4fa4ebe449460276d/check-runs` names check-runs 145803028335 and 145803027990 as `completed/failure`, both printing `Refused: andyholst … (permission: {…API rate limit exceeded for installation…, "status": "403"} none)` (proven: rc=0 at head 2cacc4d3e3c972d22da7b1950f50a62c759a5432)
- [x] Replace the one-line permission read with the bounded retry in the guard body of every workflow that carries it: `grep -rl 'for attempt in 1 2 3; do' .github/workflows | wc -l` = 35 sites, each with the `rate limited (attempt` line (proven: rc=0 at head 2cacc4d3e3c972d22da7b1950f50a62c759a5432)
- [x] Extend the fake-`gh` chef in `tests/test_workflow_guards.py` with `throttle_times=N` and a call counter (`GUARD_FAKE_CALLS`), and make the retry pause zero in the suite via `GUARD_RETRY_DELAY`
- [x] Add the tests the new scenarios name: `test_a_throttled_permission_read_is_retried_and_the_collaborator_passes`, `test_a_permission_read_throttled_past_the_bound_is_refused_naming_the_throttle`, `test_a_stranger_is_refused_on_a_single_permission_read`
- [x] Run the guard suite and the workflow gates: `pytest tests/test_workflow_guards.py -q` rc=0 (19 passed), `make check-workflows` rc=0, `make lint` rc=0, `make changes-index` rc=0, `make check-docs` rc=0, `make check-wiring` rc=0, `make openspec-validate NAME=guard-permission-retry` rc=0
- [x] Verification, measured before pushing: the guard suite exits 0 and every gate above exits 0
