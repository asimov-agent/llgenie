# The scanner-deferral record belongs to the run (#5893)

**Issue:** [#5893](https://github.com/asimov-agent/llgenie/issues/5893)
**OpenSpec change:** `scan-fixture-deferral-state` (capability `scanner-deferral-state`)

## What was verified

Against `origin/main` `b906b7ad40022d8ee5b8188490f261bf210418bd`, workflow `398132862`, run
`47270596227`, step 10 (`gh run view 47270596227 --repo asimov-agent/llgenie --log`, lines 452-476):

```
2026-12-04T05:11:06Z [security-scan] syft: the registry cannot answer for ghcr.io/asimov-agent/llgenie/syft:1844da087d23, so the pinned image sha256:f59cf75c939fd1d9d49f33fca1edadbba3ad2249b7e4867b2cf5b71e555b7f1e cannot be verified (issue #2609)
2026-12-04T05:11:06Z make: *** [mk/security.mk:86: security-scan-fixture] Error 1
```

`syft:1844da087d23` is a deferral — built by an earlier step of the same job and never pushed, so
the registry has no index for it. The record that tells a later step about it lived at
`REPORTS/.scanner-deferrals.json` (`scripts/security_scan.py:429`), and the fixture recipe
(`mk/security.mk:86`) sets `SECURITY_REPORTS` to `security-reports-fixture/`. Different directory,
empty record, registry asked, lane aborted.

## Decisions

- The record is a fact of the **run**. `deferral_state()` now resolves it from
  `RUN_STATE_DIR` (`SCANNER_STATE_DIR`, default `security-reports/`) — one file, one path, whatever a
  step's report directory is.
- The fixture recipe names `SCANNER_STATE_DIR` explicitly so the shared record is visible in the
  target that was failing, instead of relying on a default.
- The old keying is reproduced as a test: a record invisible to the run exits with the exact line the
  lane printed, so the failure mode is pinned, not assumed.

## Status

`pytest tests/test_security_scan.py -q` → 113 passed, rc=0 (111 before, +2 new). `make -s
openspec-validate NAME=scan-fixture-deferral-state` rc=0. Live proof of the daily lane reaching the
fixture step comes from the lane's own next scheduled run — the agent does not dispatch pipelines
(CI pipeline discipline).
