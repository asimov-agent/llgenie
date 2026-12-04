# Tasks

- [x] 1. Declare `pull-requests: write` in `.github/workflows/zero-job-pending.yml`'s top-level `permissions:` block, with the measured run beside it (proven: `make check-workflows` rc=0)
- [x] 2. Add the stalled-jobs step to the write-scope roster in `tests/test_bot_write_tokens.py` and assert its effective scope is `pull-requests: write` (proven: `pytest tests/test_bot_write_tokens.py -q` rc=0, 9 tests)
- [x] 3. Assert that same step is handed `${{ github.token }}`, not the owner PAT (proven: the scope test's second assertion, same run rc=0)
- [x] 4. Prove the class with a negative control: strip the scope from the parsed workflow and show the assertion fails while `issues: write` survives (proven: `pytest tests/test_bot_write_tokens.py -q` rc=0, `test_a_pr_commenting_step_without_the_scope_is_caught`)
- [x] 5. Confirm the watchdog still exits 3 on a genuine comment failure (proven: `pytest tests/test_stalled_job_watchdog.py -q` rc=0, 13 tests)
- [x] 6. Docs trio: `agent-wiki/` note + `docs/changes.d/` row + `make changes-index`, then `make check-docs` (proven: `[check-docs] ok`, rc=0)
- [x] 7. Gates on this tree: `make lint`, `make check-workflows`, `make openspec-validate NAME=stalled-job-comment-scope`, `make lane-preflight` (proven: each rc=0 before push)
