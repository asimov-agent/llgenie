## Why

`acceptance-writeback-reeval.yml` checks out `main` and then re-runs `make check-pr-acceptance` at the write-back head — but an OPEN PR's head is by definition not on `main`. `scripts/check_pr_acceptance.py` reads the squash range with `git merge-base <base> <rev>`, which raises when the rev is absent from the checkout, and the gate turns that into a blocking `squash-range` violation. Measured on PR #3438 head `6bae678893602eed8d1fab2152c44e618ce7a2fa`: the gate is rc=0 locally, yet dispatch run `46393084030` (job `141765072311`) published check-run `141768421510` as `failure` with `fatal: Not a valid commit name 6bae6788…`. Every valid write-back on an open PR therefore posts a red diagnostic the reviewer lane cannot clear, and the PR is re-measured repeatedly (issue #3472).

## What Changes

- The re-eval consumer makes the cited head readable before the gate runs: it fetches the open PR ref (`git fetch --no-tags origin pull/<pr>/head`) when the head commit is missing from the checkout.
- If the head still cannot be read, the consumer drops `PR_BASE` for that one call, so the squash half is skipped. The squash text is a merged-PR concern; skipping it never greens an unproven tick — the acceptance boxes and the head-anchored proofs still decide the verdict.
- The workflow gains the fetch step explicitly, and the reason is printed so a reviewer can see which half was measured.
- `scripts/check_pr_acceptance.py` itself is NOT changed: no gate weakening, no tick, no push.

## Capabilities

### Added Capabilities

- `acceptance-reeval-head`: the write-back re-eval verdict is decided by the acceptance criteria at the cited head, never by whether that head happens to be in the checkout.

### Modified Capabilities

- (none — `openspec/specs/` is empty; the requirement is new)
