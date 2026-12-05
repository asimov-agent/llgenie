# 2026-12-05 acceptance-reeval-head (#3472)

## What was verified against the spec

`acceptance-writeback-reeval.yml` judged an OPEN PR head against a checkout of `main` it could not
read. The gate's squash half calls `git merge-base <base> <rev>`, which raises when `rev` is not in
the checkout, and `scripts/check_pr_acceptance.py` turns that into a blocking `squash-range`
violation. Measured at PR #3438 head `6bae678893602eed8d1fab2152c44e618ce7a2fa`: the gate is rc=0
locally at that head, yet dispatch run `46393084030` (job `141765072311`) published check-run
`141768421510` as `failure` with `fatal: Not a valid commit name 6bae6788…`.

## Key decisions

- Fetch the PR ref (`git fetch --no-tags origin pull/<pr>/head`) rather than hand the gate a fake
  base: the squash half stays a real measurement whenever the head can be brought in.
- Only when the head is still unreadable does the consumer drop `PR_BASE` for that one call. The
  squash text is what GitHub reads when a PR is MERGED, so it has no bearing on an open head.
- The gate itself is untouched. A regression test runs `check_pr_acceptance.py` with an unreadable
  base and asserts it still reds on the squash range, so the skip lives in the consumer, not in the
  rule.

## Current status

OpenSpec change `acceptance-reeval-head` validates; `pytest tests/test_acceptance_writeback_reeval.py`
is 20 passed at this head. Issue #3472 stays open until the closing PR merges (the PR closes it).
