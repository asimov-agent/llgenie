# Tasks: engine-build-dispatch-retry

- [x] Measure the throttle from the lane's own logs: trigger run 47561321590 carries 26 rate-limit
  dispatch failures and run 47555277542 carries 27 (proven:
  `gh run view 47561321590 --repo asimov-agent/llgenie --log | grep -c "rate limit exceeded for
  installation"` rc=0 → 26)
- [x] Add the bounded retry to `_dispatch_cell` in `scripts/engine_build_trigger.py` — rate-limit
  refusals retried, every other refusal returned at once, the attempts spent named in the failure text
  (proven: `pytest tests/test_engine_build_trigger.py -q` rc=0)
- [x] Add the three tests named in the spec scenarios to `tests/test_engine_build_trigger.py`
  (proven: `pytest tests/test_engine_build_trigger.py -q` rc=0 → 61 passed with
  `tests/test_engine_build_pr_trigger.py`)
- [x] Run the hermetic gates that read this change: `make lint`, `make check-workflows`,
  `make check-docs`, `make check-wiring`, `make check-proc-gate`, `make check-package-layers`,
  `make openspec-validate NAME=engine-build-dispatch-retry` (proven: each rc=0)
- [x] Verification, measured before pushing: the trigger suite exits 0 and every gate above exits 0
  (proven: `pytest tests/test_engine_build_trigger.py tests/test_engine_build_pr_trigger.py -q` rc=0,
  61 passed)
