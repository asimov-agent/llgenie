# Tasks: secret-history-scan-scoped

- [x] 1. Add `--log-opts "HEAD --first-parent"` to `_secret-scan-history` in `mk/security.mk` and update its help line.
- [x] 2. Scope `_git_scan` in `scripts/secret_scan_self_test.py` and add the side-branch scope control (scoped scan green, unscoped scan red).
- [x] 3. Pin the scope in `tests/test_secret_scan.py` (recipe carries the flag; self-test carries the control).
- [x] 4. Update the `.github/workflows/pipeline.yml` history-scan comment to state the landing-chain scope.
- [x] 5. Docs pair: `agent-wiki/2026-12-02-secret-history-scan-scope.md` + `docs/changes.d/` row + `make changes-index`; `make check-docs` rc=0. (rc=0 at head 623b77ac1bb6c2740e8040d61d1e9ed4fbb6b497)
- [x] 6. Local proofs before push: `make lint` rc=0, `make check-workflows` rc=0, `make check-wiring` rc=0, `make secret-scan-self-test` rc=0, `make openspec-validate NAME=secret-history-scan-scoped` rc=0, targeted `pytest tests/test_secret_scan.py` 10 passed rc=0.
- [x] 7. Verify at the final head that a scoped scan of main reports no leaks (proven: `make secret-scan-history` rc=0, 1294 commits, no leaks, at head 623b77ac1bb6c2740e8040d61d1e9ed4fbb6b497) while the full-ref scan of the primary clone reports the 47 side-ref findings, none of which is an ancestor of `origin/main` (measured 2026-12-02).
