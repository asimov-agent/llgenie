# Tasks — force-issue-label-scope-3185

- [x] 1. Scope `FORCE_ISSUE` in `.github/workflows/issue-bot.yml` to `workflow_dispatch` with a non-empty
      `inputs.issue_number` or an `issues` `labeled` event with label `agent:implement`; every other label
      leaves it empty. Keep #3116's loud cap failure, the `blocked` guard and the optional dispatch form.
- [x] 2. Add `tests/test_issue_bot_trigger_scope.py`: evaluate the real expression for an incidental
      label, the `agent:implement` label, a blank dispatch and a numbered dispatch; assert the real
      `make -n issue-bot-dispatch` recipe receives no `--force-issue` for an empty value and the flag for
      a number; pin that the pre-fix expression fails the incidental-label case.
- [x] 3. Caption the workflow's `FORCE_ISSUE` comment with the scoped contract so the file no longer says
      every label event is the explicit ask.
- [x] 4. Docs in the same commit as the change: `agent-wiki/2026-11-29-force-issue-label-scope-3185.md`
      (names #3185 and the PR) and `docs/changes.d/2026-11-29-force-issue-label-scope-3185.md`, with
      `CHANGES.md` rendered by `make changes-index`.
- [x] 5. Verification before push (tick only with rc=0 evidence): the new test file passes on the fixed
      tree, `make check-workflows`, `make check-wiring`, `make check-docs`, `make test-unit` and
      `make openspec-validate NAME=force-issue-label-scope-3185` all exit 0 at the final head.
