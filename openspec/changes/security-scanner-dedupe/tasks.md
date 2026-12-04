# Tasks: security-scanner-dedupe

- [x] 1. Group the board by `(advisory, package)` (drop the scanner from the dedupe key) in `board_index`/`_marker_key`; collect ALL markers per body via `MARKER_RE.findall`. (proven: pytest tests/test_security_issues.py rc=0)
- [x] 2. `body_for` accepts `extra_markers` and renders them right after the first-line marker; `apply` merges the canonical body's markers and the duplicate group's markers into the updated body. (proven: pytest tests/test_security_issues.py rc=0)
- [x] 3. `reconcile` matches closed scan-evidence issues by `(advisory, package)` against any marker in the body. (proven: pytest tests/test_security_issues.py rc=0)
- [x] 4. `make check-security-issues` guards: dedupe key contains no scanner; a body with extra markers round-trips every marker through `MARKER_RE`. (proven: pytest tests/test_security_issues.py rc=0)
- [x] 5. Tests in `tests/test_security_issues.py`: cross-scanner pair updates one issue (no second create); merged body carries both markers; board_index canonicalizes the lowest number across scanners; reconcile reopens on either scanner; targeted pytest rc=0. (proven: 31 passed rc=0)
- [x] 6. `scripts/security_issues.py dedupe` wired to `make security-dedupe`: fold each extra's markers into the canonical body, comment the merge link, close extras with `--reason duplicate` (DRY=1 previews). (proven: pytest tests/test_security_issues.py rc=0)
- [x] 7. Board read moves to the issues REST endpoint (`gh issue list` rejects `--page`, measured gh 2.106.1); stub and the page-by-page test updated to the `page=` form. (proven: pytest tests/test_security_issues.py rc=0)
- [x] 10. Consumers aligned: `security_bumps.matched_issues` looks up the dedupe key so the bump PR closes the canonical whichever scanner filed it, and its gh stub serves the REST board read. (proven: pytest tests/test_security_bumps.py tests/test_security_issues.py rc=0, 46 passed)
- [x] 8. Docs trio: `agent-wiki/2026-12-04-security-scanner-dedupe-5066.md` + `docs/changes.d/2026-12-04-security-scanner-dedupe-5066.md` (one row) + `make changes-index` + `make check-docs` rc=0.
- [x] 9. Pre-push proofs at the final head: `make openspec-validate NAME=security-scanner-dedupe` rc=0, `make check-security-issues` rc=0, `make lint` rc=0, `make lane-preflight` prints `preflight: OK`, targeted suites `tests/test_security_issues.py` rc=0.
