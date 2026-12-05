# Tasks: acceptance-writeback-readback

- [x] Add `_verify_readback` to `scripts/acceptance_writeback.py`: re-fetch after PATCH, assert every cited run id and head sha is in the acceptance section; `BodyError` names the body and the missing token. (proven: `pytest tests/test_acceptance_writeback.py -q` rc=0, 25 passed)
- [x] Wire the read-back into the `writeback` command (skip on `--dry`) and add the `--pr` PR-mirror tick+read-back path. (proven: same battery, `test_writeback_mirrors_the_pr_and_reads_both_bodies_back` rc=0)
- [x] Add the negative control (PATCH drops the run token -> red naming the criterion) and the restored control (no drop -> green with `read-back OK`) to `tests/test_acceptance_writeback.py`. (proven: rc=0 25 passed; the pre-existing `test_writeback_lands_when_the_cited_run_is_green` is the untouched pre-fix baseline that still passes)
- [x] Validate the change: `make openspec-validate NAME=acceptance-writeback-readback` exits 0. (proven: rc=0 "Change 'acceptance-writeback-readback' is valid")
- [x] Re-anchor issue #3316's five criteria and PR #3329's mirrors with `run=46279136031` and the merge head `de07b1287d54562732d38fe88b2e9a1c7c244443` using the seam itself, then byte-verify with a fresh `gh api` read and post the verifying comment quoting that fresh read. (proven: live read-back after the PATCH carries all five tokens; comment posted on #3316)
