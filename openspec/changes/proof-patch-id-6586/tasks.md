# Tasks: proof-patch-id-6586

- [x] 1. `_lane_patch_id`, `_proof_head_current` and the `at patch <id>` form in `scripts/check_pr_acceptance.py`; production seams use `_proof_head_current`.
- [x] 2. `patch-id` subcommand and `make lane-patch-id`.
- [x] 3. Five real-git tests in `tests/test_check_pr_acceptance.py` (rebase survives, old sha, changed change goes red, short token, CLI).
- [x] 4. Docs: `docs/BOTS.md` prose, agent-wiki record, changes.d fragment.
- [x] 5. Pre-push proofs: targeted pytest rc=0, `make openspec-validate NAME=proof-patch-id-6586` rc=0, `make lane-preflight` OK, `make test-unit` rc=0.
