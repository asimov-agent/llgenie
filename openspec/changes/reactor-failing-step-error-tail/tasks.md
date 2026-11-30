# Tasks — reactor-failing-step-error-tail

- [x] `scripts/run_failure_reactor.py::failing_log_tail`: prefer the failing step's error block over
      the trailing cleanup lines, keep the 40-line cap and the loud-note / no-error fallbacks.
- [x] `scripts/run_failure_reactor.py::issue_body`: replace the raw-tail promise at the failure-class
      criterion and the `## Technical` label with wording that names the quoted failing-step error.
- [x] Negative-control test `tests/test_run_failure_reactor.py::test_failing_log_tail_surfaces_the_failing_step_error_over_cleanup`
      FAILS on the pre-fix tree (the error is absent) and PASSES on the fix, with output recorded.
- [x] End-to-end test `tests/test_run_failure_reactor.py::test_a_filed_tracker_quotes_the_failing_step_error_not_cleanup`
      FAILS on the pre-fix tree and PASSES on the fix, proving the filed tracker's Technical section
      carries the error and no cleanup.
- [x] Reactor suite green: `python3 -m pytest tests/test_run_failure_reactor.py -q` all pass.
- [x] Gates green: `make check-workflows check-docs check-wiring check-dispatch-forms lint`.
- [x] Openspec validation: `make openspec-validate NAME=reactor-failing-step-error-tail` exits 0.
- [x] Docs trio: `agent-wiki/2026-11-30-reactor-failing-step-error-tail-3475.md`, its
      `docs/changes.d` row and regenerated `CHANGES.md`.
