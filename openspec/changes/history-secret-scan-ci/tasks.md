## Tasks

- [x] 1. Add `make secret-scan-history` as a Linux-only step after `make secret-scan` in the `lint` job of `.github/workflows/pipeline.yml`, keeping the digest and `--redact` unchanged.
- [x] 2. Extend `scripts/secret_scan_self_test.py` with a real-git-repo history control: a value in an earlier commit, removed from HEAD, reds the history scan while the working tree is green and the value is never printed.
- [x] 3. Correct the `secret-scan-history` help text in `mk/security.mk`: remove the stale shallow-clone claim; name the full-history CI job and the host worktree case.
- [x] 4. Update `tests/test_secret_scan.py`: assert CI runs the history step and that the help text no longer claims a shallow clone.
- [x] 5. Prove with the pinned gitleaks image on a real full clone that `make secret-scan-history` runs clean, and that the self-test's history control fires while HEAD is green.
- [x] 6. Green locally: `make test-unit`, `make check-workflows`, `make ci-lint`, `make openspec-validate NAME=history-secret-scan-ci`, `make lane-preflight`, focused `tests/test_secret_scan.py`.
- [x] 7. Add the agent-wiki note + one change fragment and prepare a one-PR body with `## Acceptance criteria` closing #3170; never merge or arm auto-merge.
