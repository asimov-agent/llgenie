# Tasks: trend-gate-ci-token

- [x] Add `env: GH_TOKEN: ${{ github.token }}` to the trend-freshness-gate step in `.github/workflows/ci-hf-live.yml`
- [x] Pin it in `tests/test_ci_hf_live_workflow.py` (fails if the step loses the token)
- [x] Add the #1123 docs pair (agent-wiki note + docs/changes.d row) naming issue #4987 and the PR
- [x] Verify at the head: `pytest tests/test_ci_hf_live_workflow.py`, `make check-workflows`, `make lint`, `make check-docs`, `make openspec-validate NAME=trend-gate-ci-token` all exit 0
