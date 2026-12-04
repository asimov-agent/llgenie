# The daily security-scan lane gets the ceiling it measured (#5892)

**Issue:** [#5892](https://github.com/asimov-agent/llgenie/issues/5892)
**OpenSpec change:** `security-scan-ceiling` (capability `security-scan-ceiling`)

## What was verified

Against `origin/main` `b906b7ad40022d8ee5b8188490f261bf210418bd`, workflow `398132862`
(`security-scan.yml`, cron `5 4 * * *`) has one `success` in its last 30 runs (`43787049546`, a
16-minute dispatch). The rest are `failure` or `cancelled`.

Run `47270596227` (schedule, head `765c4b3ae25f`, 05:00:06Z → 06:05:17Z, `cancelled`): the `scan`
job (id 144832044792) started 05:00:16Z, completed steps 1-9, failed step 10
(`make security-scan-fixture`, 05:11:06Z), skipped step 11 (`make security-verdict`), and was killed
while step 12 `make security-issues` was still `in_progress`. The log's last line is
`2026-12-04T05:41:38.6063408Z` — a `gh issue create` for `GHSA-vp52-pcj8-j9qc`
(`google.golang.org/grpc`) that never completed. Steps 13-17 —
`security-issues-reconcile`, `security-bumps`, SARIF upload, SBOM upload, verdict hand-off — never
ran. Run `46758350349` lasted 65 minutes before the same kind of cancel.

`scripts/security_issues.py`'s `_gh`/`_gh_api` call `run_ok(cmd)`; `scripts/proc.py`'s
`run_ok` defaults `timeout` to `None`, so one stalled tracker call consumes the remaining minutes
with no line in the log.

## Decisions

- The `scan` job's ceiling is **120 minutes**, not a guess: the guard's own ceiling is 10 and the
  measured kill happened at 60 with the lane's second half unstarted.
- The ceiling is **guard-enforced**. `check_scheduled_job_timeouts` (#2317) only requires that a
  ceiling exists; `check_security_scan_ceiling()` now refuses a value below
  `SECURITY_SCAN_MIN_CEILING = 120`, so the number cannot drift back to 60.
- Tracker calls are bounded at 60 seconds each (`GH_CALL_TIMEOUT`, overridable through
  `SECURITY_ISSUE_CALL_TIMEOUT`). A stalled call exits naming the command and the bound — it is not
  swallowed and not left hanging.

## Status

`pytest tests/test_workflows_valid.py tests/test_security_issues.py -q` → 89 passed, rc=0.
`make -s check-workflows` → OK, rc=0, with the new rule named in the OK line. `make -s lint` rc=0,
`make -s openspec-validate NAME=security-scan-ceiling` rc=0.

Not covered here, filed separately: the `make security-scan-fixture` failure at step 10
(`mk/security.mk:86`, #5892's `Not covered` item) and the 10 publish cells `make
security-scan-coverage` reports MISSING while the engine-build dispatch storm holds images back
(#3157).
