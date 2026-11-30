# reactor-failing-step-error-tail — a run-fixer tracker quotes the failing step's error, not post-job cleanup

## Why

Issue #3466's tracker told its implementer to name the failure class "from the failing step's
logged error in the Technical tail". The tail the reactor wrote was the LAST 40 non-blank lines of
`gh run view <id> --log-failed --job <id>`: artifact-upload output, `Post job cleanup`, git config
commands and a Node deprecation warning. The actual cause — `[check-pr-acceptance] 5 violation(s)`
and `make: *** [mk/gates.mk:161: check-pr-acceptance] Error 1` (run `46377552508`, job
`141711818998`, head `fd1323690868`) — was nowhere in the tracker. A triager following the issue
must guess the class or read a log that may have expired by the time the work is picked up.

## What changes

- `scripts/run_failure_reactor.py::failing_log_tail` selects the failing step's error from the job
  log (the last error-bearing step/group when group markers exist, otherwise a bounded window
  around the last error line), drops post-job cleanup lines, keeps the `LOG_TAIL_LINES = 40` cap and
  keeps the loud-note fallback for an unreadable log or missing job id. A log with no detectable
  error still keeps the raw tail, so existing behaviour is preserved.
- `scripts/run_failure_reactor.py::issue_body` stops calling the embedded text a raw "Failing log
  tail": it names the failing step's error with cleanup omitted, and the acceptance criterion says
  the class comes from that quoted error.
- Negative-control regression tests in `tests/test_run_failure_reactor.py` with a fixture log whose
  last 40 lines are artifact/cleanup output and whose error is earlier: the error IS in the returned
  tail and in the filed tracker, the cleanup lines are NOT.

## Impact

- Every reactor-filed tracker carries its own cause at the top of the thread, so the failure class
  can be identified from evidence at the named head without an expired-log hunt.
- No routing, dedupe, claim, dispatch or security-scan behaviour changes; no gate is weakened.
