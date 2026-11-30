# Tasks

- [x] 1. `scripts/security_scan.py` admits only `{schedule, workflow_dispatch}`: replace the two-name `NEVER_GATING` loops with a fail-closed subset check that names each extra trigger/event and #738
- [x] 2. The `OK` line of `check()` no longer names the read workflow triggers as expected
- [x] 3. `tests/test_security_scan.py` adds five behaviour-level negative controls (`pull_request_target`, `pull_request_review`, `merge_group`, `workflow_run`, `issue_comment`) built from the real workflow, each red with the event and #738 named, plus a green unmodified baseline
- [x] 4. The existing policy test also covers a known-but-not-admitted enforcement event (`issues`) reding by name
- [x] 5. Dated agent-wiki note and indexed `docs/changes.d` fragment land with the code
- [x] 6. In the worktree: `make check-security-scan check-workflows lint changes-index check-docs`, `make openspec-validate NAME=scan-trigger-fail-closed` and the full `tests/test_security_scan.py` pass at the final head; both negative controls are quoted with their actual failing output
