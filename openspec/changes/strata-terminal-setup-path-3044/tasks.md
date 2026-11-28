## 1. Resolve the map source

- [x] 1.1 Added one `setup_path()` resolver in `scripts/strata_models.py` (root `setup.py` else
      `terminal/setup.py`, named error when neither exists).
- [x] 1.2 `load_setup()` uses the resolved file and puts its parent directory on `sys.path`, with the
      checkout root as fallback.
- [x] 1.3 `vendor()` copies the resolved file, searches its parent for the import surface, and
      records `source_path` in the vendor manifest; the generated map's `source` stays canonical.

## 2. Negative control

- [x] 2.1 Added `tests/test_strata_terminal_setup.py` with a `terminal/setup.py` fixture and a
      `strata_control` sibling import, asserting extract / sync / hermetic check and the manifest
      path.
- [x] 2.2 Proved the control FAILS on the pre-fix tree and PASSES on the fix: `4 failed in 0.09s`
      (base c374a55671aa1311d8845451c1bd6a86401b7fef, docker `llgenie/test`, rc=1) versus
      `4 passed in 0.05s` on the fix (rc=0), both from
      `python3 -m pytest tests/test_strata_terminal_setup.py -q -p no:cacheprovider`.

## 3. Verify

- [x] 3.1 `make check-strata-models` rc=0 at the branch head; the five-file Strata pytest set is
      55 passed / 4 failed, those four being the pre-existing `test_strata_download.py` pty failures
      that reproduce identically on the untouched base and are excluded from `make test-unit`.
- [x] 3.2 `make openspec-validate NAME=strata-terminal-setup-path-3044` rc=0 ("Change ... is valid")
      and `make lane-preflight` prints `preflight: OK` at the branch head.
- [x] 3.3 One atomic commit and a ready-for-review PR closing #3044, green CI and auto-merge read
      back (`gh pr view --json autoMergeRequest`) — recorded in the #3044 finish comment.
