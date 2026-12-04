# Fix: the daily security-scan lane gets the ceiling the measured work needs, and its tracker calls are bounded

## Why

The daily `security-scan` lane is the repository's only source of vulnerability truth, and it keeps
dying before it finishes. Measured on `origin/main` `b906b7ad40022d8ee5b8188490f261bf210418bd`:

- run `47270596227` (schedule, head `765c4b3ae25f`, created 05:00:06Z, updated 06:05:17Z, conclusion
  `cancelled`): the `scan` job started 05:00:16Z, completed steps 1-9, failed step 10
  (`make security-scan-fixture`), and was killed while step 12 `make security-issues` was still
  `in_progress`. Its last log line is `2026-12-04T05:41:38Z`, a `gh issue create` for
  `GHSA-vp52-pcj8-j9qc`. Steps 13-17 — `security-issues-reconcile`, `security-bumps`, the SARIF
  upload, the SBOM upload and the verdict hand-off — never ran.
- run `46758350349` (22:18:43Z → 23:23:55Z, 65 minutes) hit the same 60-minute job ceiling.
- of the last 30 runs of workflow `398132862`, one completed `success` (`43787049546`, a
  16-minute `workflow_dispatch`); the rest are `failure` or `cancelled`.

`check_scheduled_job_timeouts` (#2317) only proves a ceiling **exists**. It cannot see a ceiling that
exists and is too small, which is the measured defect here. And `scripts/security_issues.py` calls
`run_ok(cmd)` with no timeout, while `scripts/proc.py` defaults `timeout` to `None` — so a single
stalled tracker call consumes the lane's remaining minutes silently.

## What changes

1. `.github/workflows/security-scan.yml`: the `scan` job declares `timeout-minutes: 120`, with the
   measured runs named in the comment so the number is evidence.
2. `scripts/security_issues.py`: every `gh` call is bounded by `GH_CALL_TIMEOUT` (60 s,
   `SECURITY_ISSUE_CALL_TIMEOUT`-overridable). A call that does not answer exits the step naming the
   command and the bound — loud, not a hang.
3. `scripts/check_workflows.py`: `check_security_scan_ceiling()` refuses a `scan` job ceiling below
   `SECURITY_SCAN_MIN_CEILING = 120`, so the ceiling cannot drift back to 60.

## Impact

- **Positive**: the daily lane reaches reconcile, bumps, SARIF, SBOM and the verdict — the steps that
  close advisories instead of only opening them. A stalled tracker call fails fast and named.
- **Negative**: none intended. The lane runs longer on the runner; the ceiling is bounded, so it
  cannot run unbounded.

## Who

Owner: the CI pipelines lane (`agent:ci-pipelines-maintainer`). Issue: #5892.
