## 1. Make the deferral durable across steps (issue #5063)

- [x] Write the deferral ref and its daemon digest to a file in the reports dir from
  `verify_pinned_digest(..., built=True)`.
  (proven: `pytest tests/test_security_scan.py -q -k deferral` rc=0, 4 passed)
- [x] Read that file in `ensure_image` so a ref the run built takes the deferral path, and refuse a
  local copy whose digest differs from the recorded deferral.
  (proven: `pytest tests/test_security_scan.py -q -k "honoured_in_the_next or differs_from_the_deferral"` rc=0, 2 passed)
- [x] Test both hermetically through the docker stub.
  (proven: `pytest tests/test_security_scan.py -q` rc=0, 102 passed)

## 2. Fetch every published cell's report without collisions (issue #5064)

Not covered here: the four engine x variant cells that never produced a publish-time report at all
is its own issue, https://github.com/asimov-agent/llgenie/issues/5062.

- [x] Paginate the successful publish runs newest-first and stop when coverage is complete.
  (proven: `pytest tests/test_fetch_published_scans.py -q -k coverage_complete` rc=0, 1 passed)
- [x] Download each `published-scan-*` artifact into its own directory.
  (proven: `pytest tests/test_fetch_published_scans.py -q -k its_own_directory` rc=0, 1 passed)
- [x] Distinguish "no artifact in this run" from "the download failed" in the log.
  (proven: `pytest tests/test_fetch_published_scans.py -q -k "download_failure or no_artifact"` rc=0, 2 passed)
- [x] Test the collision and the stop condition hermetically through the gh seam.
  (proven: `pytest tests/test_fetch_published_scans.py -q` rc=0, 6 passed)

## 3. Verify before the push

- [x] `make openspec-validate NAME=security-scan-report-fold` rc=0
  (proven: rc=0, "Change 'security-scan-report-fold' is valid")
- [x] `pytest tests/test_security_scan.py tests/test_fetch_published_scans.py -q` rc=0
  (proven: rc=0, 108 passed)
- [x] The change carries its own record: `agent-wiki/2026-12-04-security-scan-report-fold.md` and
  its `docs/changes.d/` row.
  (proven: `make -s check-docs` rc=0)
