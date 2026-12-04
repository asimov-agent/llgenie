# Tasks

- [x] Reproduce the tokenless step from the tree: the `verify the merged PR closed its issues` step's env has no token
- [x] Give the closure step `GH_TOKEN: ${{ github.token }}` and replace the comment that claims no token is needed
- [x] Derive the rule in `tests/test_bot_write_tokens.py`: a step running a make target whose recipe calls `gh` must declare a credential
- [x] Negative control: the derived test fails on the pre-fix workflow and passes after the change
- [x] `make check-workflows`, `make lint` and `make openspec-validate NAME=verify-closure-token` are green on this tree
- [x] Scope the owner-PAT pin in `tests/test_auto_merge.py` to the merge step and prove every job-token step is a read: `pytest tests/test_auto_merge.py -q -k "owner_pat or verify_closure or closure"` rc=0, 11 passed
- [x] Docs trio (agent-wiki note, `docs/changes.d/` row, `make changes-index`) written and `make check-docs` green
