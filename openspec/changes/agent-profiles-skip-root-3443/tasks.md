# Tasks

- [x] Reproduce the red on pristine `origin/main@df9b06c1` with the exact container pytest command (docker `llgenie/test:latest`, `-p no:cacheprovider -q`) under `-u root`; record the green under the mapped uid.
- [x] Add the deterministic OSError seam in `tests/test_agent_profiles.py` so `Path.iterdir` raises `PermissionError` only for the fixture profiles base; all other paths delegate to the real method.
- [x] Prove the four skip assertions green under BOTH root and mapped uid; `scripts/check_agent_profiles.py` unchanged.
- [x] Prove the full `tests/test_agent_profiles.py` green under `-u root` (161 passed) and record the negative control at the pre-fix tree.
- [x] Prove the fix on clean main and on PR #3378's head (or successor) with the fix applied locally; report the fixing head sha and CI run id on #3378 and to @llgenie-planner.
- [x] `agent-wiki/2026-11-30-agent-profiles-skip-root-3443.md` + its `docs/changes.d/` row; `make check-docs` green.
- [x] `make openspec-validate NAME=agent-profiles-skip-root-3443` green; `make test-unit` and focused pytest green.
- [x] PR opened ready-for-review against `asimov-agent/llgenie:main` from `ci/fix-agent-profiles-snapshot-race`, closing #3443. No merge, no auto-merge arm, no push to `main`.
