# Tasks

- [x] Re-measure the class with the derived scan on the tip the branch ships from: 12 steps across
  7 workflows (measured on `origin/main` `99d11dc77f86aa73cd1bac881af05abdd47ee8d0`).
- [x] Declare `GH_TOKEN: ${{ github.token }}` on every job that contains such a step: `ci.yml/guard`,
  `scope.yml/scope`, `ci-frozen-reaper.yml/reap`, `engine-build.yml/build`, `rebase-bot.yml/rebase`,
  `registry-liveness.yml/liveness`, `run-failure-reactor.yml/react`.
- [x] Add `gh_roster_findings()` and its negative control to `tests/test_bot_write_tokens.py`.
  Verified: `pytest tests/test_bot_write_tokens.py -q` → 13 passed, rc=0.
- [x] Record the change in the docs trio (`agent-wiki/`, `docs/changes.d/`, `CHANGES.md`) and validate
  the change: `make -s openspec-validate NAME=gh-credential-roster` rc=0, `make -s check-workflows`
  rc=0, `make -s lane-preflight` → `preflight: OK`.
