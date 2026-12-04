# Fix: the scanner-deferral record belongs to the run, not to the step that wrote it

## Why

`make security-scan-fixture` aborts the daily security lane. Measured on `origin/main`
`b906b7ad40022d8ee5b8188490f261bf210418bd`, run `47270596227`, step 10 (2026-12-04T05:11:06Z):

```
[security-scan] syft: the registry cannot answer for ghcr.io/asimov-agent/llgenie/syft:1844da087d23, so the pinned image sha256:f59cf75c939fd1d9d49f33fca1edadbba3ad2249b7e4867b2cf5b71e555b7f1e cannot be verified (issue #2609)
make: *** [mk/security.mk:86: security-scan-fixture] Error 1
```

`syft:1844da087d23` is a **deferral**: an image this run built locally and never pushed, so the
registry has no index for it (issue #2518). The run remembers deferrals in
`DEFERRAL_STATE = ... or (REPORTS / ".scanner-deferrals.json")` — keyed to `SECURITY_REPORTS`. Every
step of the lane is its own process, so the record file is the only memory between them (#5063).
The fixture step points `SECURITY_REPORTS` at `security-reports-fixture/` (`mk/security.mk:86`), a
different directory from the one the `structure` and `images` steps wrote, so it reads an empty
record, re-asks the registry for the unpublished ref, and exits.

## What changes

1. `scripts/security_scan.py`: the record path is computed by `deferral_state()` from
   `RUN_STATE_DIR` (`SCANNER_STATE_DIR`, defaulting to the repository's `security-reports/`), never
   from the report directory of whichever step is running.
2. `mk/security.mk`: the fixture recipe names `SCANNER_STATE_DIR` explicitly, so the shared record is
   visible in the target that was failing.

## Impact

- **Positive**: the fixture step honours deferrals recorded by earlier steps, the daily lane stops
  carrying a step that fails for scanner plumbing, and the coverage/verdict steps judge real reports.
- **Negative**: none intended. The record file is a run-local, git-ignored artifact.

## Who

Owner: the security lane. Issue: #5893.
