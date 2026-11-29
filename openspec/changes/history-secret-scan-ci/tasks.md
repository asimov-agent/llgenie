## Tasks

- [x] 1. Add `make secret-scan-history` as a Linux-only step after `make secret-scan` in the `lint` job of `.github/workflows/pipeline.yml`, keeping the digest and `--redact` unchanged.
- [x] 2. Extend `scripts/secret_scan_self_test.py` with a real-git-repo history control: a value in an earlier commit, removed from HEAD, reds the history scan while the working tree is green and the value is never printed.
- [x] 3. Correct the `secret-scan-history` help text in `mk/security.mk`: remove the stale shallow-clone claim; name the full-history CI job and the host worktree case.
- [x] 4. Update `tests/test_secret_scan.py`: assert CI runs the history step and that the help text no longer claims a shallow clone.
- [ ] 5. Prove on a real CI run that the history step executes (`N commits scanned`, exit 0) and that the self-test's history control fires with the tree green.
- [ ] 6. Green locally: `make test-unit`, `make check-workflows`, `make ci-lint`, `make openspec-validate NAME=history-secret-scan-ci`, `make lane-preflight`.
- [ ] 7. Push one ready-for-review PR closing #3170 with an `## Acceptance criteria` section; never merge or arm auto-merge.
