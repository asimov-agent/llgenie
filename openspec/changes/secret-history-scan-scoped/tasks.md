# Tasks: secret-history-scan-scoped

- [ ] 1. Add `--log-opts "HEAD --first-parent"` to `_secret-scan-history` in `mk/security.mk` and update its help line.
- [ ] 2. Scope `_git_scan` in `scripts/secret_scan_self_test.py` and add the side-branch scope control (scoped scan green, unscoped scan red).
- [ ] 3. Pin the scope in `tests/test_secret_scan.py` (recipe carries the flag; self-test carries the control).
- [ ] 4. Update the `.github/workflows/pipeline.yml` history-scan comment to state the landing-chain scope.
- [ ] 5. Docs pair: `agent-wiki/2026-12-02-secret-history-scan-scope.md` + `docs/changes.d/` row + `make changes-index`; `make check-docs` rc=0.
- [ ] 6. Local proofs before push: `make lint`, `make check-workflows`, `make check-wiring`, `make secret-scan-self-test`, `make openspec-validate NAME=secret-history-scan-scoped`, targeted `pytest tests/test_secret_scan.py`, and a scoped history scan of main in the primary clone all rc=0.
- [ ] 7. Verify at the final head that a scoped scan of main reports no leaks while the full-ref scan reports leaks (the #4992 symptom) — replayable commands recorded in the issue/PR acceptance blocks.
