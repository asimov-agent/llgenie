## 1. Reproduce the red

- [x] Read the pre-fix failure shape: dispatch run 46393084030, reevaluate job 141765072311, diagnostic check-run 141768421510 red with `fatal: Not a valid commit name 6bae6788…` at PR #3438 head (issue #3472 Technical section)
- [x] Confirm the checkout step is `ref: main` with `fetch-depth: 0` and never fetches the cited head (`.github/workflows/acceptance-writeback-reeval.yml:112-116`)

## 2. Make the head readable

- [x] Add the workflow step that fetches `pull/<pr>/head` before the verdict step (verified: `make -s check-workflows` rc=0)
- [x] Add `_head_readable` + `_effective_base` to `scripts/acceptance_writeback_reeval.py`: fetch the PR ref, and drop `PR_BASE` only if the head still cannot be read (verified: `pytest tests/test_acceptance_writeback_reeval.py -q` rc=0, 20 passed)

## 3. Prove the gate is not weakened

- [x] A regression test runs the UNCHANGED gate with an unreadable base and asserts it still reds on the squash range (`test_the_gate_itself_still_reds_on_an_unreadable_squash_range`)
- [x] A test proves a fully-ticked write-back at a head the checkout lacks is SUCCESS, an unticked box is still failure, and a non-ancestor proof head is still failure (`test_a_write_back_at_a_head_the_checkout_lacks_verdicts_on_the_boxes`)
- [x] `scripts/check_pr_acceptance.py` appears in no hunk of this change (verified by `git diff --name-only`)

## 4. Ship it

- [x] `make lint` rc=0, `make check-wiring` rc=0, `make openspec-validate NAME=acceptance-reeval-head` rc=0, `make check-docs` rc=0
- [x] Record the lane in `agent-wiki/` and `docs/changes.d/`, regenerated into `CHANGES.md`
