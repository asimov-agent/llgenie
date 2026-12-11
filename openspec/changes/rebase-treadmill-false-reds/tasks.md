# Tasks — rebase-stable PR judgment gates (#6677)

- [x] Add `_patch_bound_ids` / `_patch_currency_stale` to `scripts/check_pr_acceptance.py` and switch the three `tick-stale-head-unflagged` emission sites (command+rc path, run-cited path, sole-vehicle body path) to patch-id-only currency; drop the `GIT_SHA` requirement from `_is_provable_tick`.
- [x] Add the pull-request-number self-reference exclusion to `scripts/check_pr_closing.py` (`claims_in` / `check_squash` discard `PR_NUMBER` from the claim set; `main`/`report` read `PR_NUMBER`).
- [x] Re-lock the sha-freshness tests in `tests/test_check_pr_acceptance.py` to the patch-id currency behaviour and add tests for the sha-free proof, the patch-id stale-on-edit case, and the intact red-run/unprovable checks.
- [x] Add self-reference exclusion tests to `tests/test_check_pr_closing.py` (own-number commit does not redden; a real unclosed different-issue claim still reds).
- [x] Add `agent-wiki/<stem>.md` + one-row `docs/changes.d/<stem>.md` + regenerated `CHANGES.md` row (#1123), referencing issue #6677 and the implementing PR.
- [x] Pre-push proofs at the head: `make openspec-validate NAME=rebase-treadmill-false-reds`, focused `pytest tests/test_check_pr_acceptance.py tests/test_check_pr_closing.py`, `make -s check-docs`, `make lane-preflight` all exit 0 with an allowlisted author.
