# Change: rebase-stable PR judgment gates (#6677)

## Why

Every open llgenie PR is red on the same two judgment gates, and the reds are not test
failures — the `linux/unit` battery passes (5627 passed) and reddens only at
`make check-pr-closing` (`ci_unit` step 57/81). Measured across the 26 open PRs against
origin/main `421ca849d`: `check-pr-acceptance` reddens 24 with `tick-stale-head-unflagged`,
`check-pr-closing` reddens 12. Both are false reds the rebase treadmill manufactures:

- **Acceptance proofs pin commit shas.** Each ticked criterion carries `(proven: <cmd>
  rc=0 at head <sha>)`. A rebase rewrites the head sha and the pre-rebase head is
  unreachable in the CI checkout, so it is neither the current head nor an ancestor —
  `tick-stale-head-unflagged` reddens every rebased lane. Measured on PR #6582: 6
  violations, all citing pre-rebase head `3b487b63` against live head `1fa59eb92`.
- **Rebase/chore commits cite the PR's own number.** The rebase-sweep commit carries
  `Issue: #<this-PR>` (or a `(#<this-PR>)` subject). `check-pr-closing` parses that as an
  implementation claim and demands an adjacent `closes #<this-PR>` — which a pull request can
  never carry, because a PR does not close itself. Measured: 11 of the 12 closing-red PRs
  (#6581, #6578, #6576, #6574, #6570, #6550, #6504, #6498, #6385, #6363, #6582) are held by
  exactly this self-claim; the real issue they close IS closed adjacently.

The repo mandates rebasing onto `main` before every merge and `main` moves on roughly every
merge, so every landing flips every open PR DIRTY, every rebase rewrites the shas and adds a
rebase commit, and both gates redden the whole board at once. Lanes spend turns re-binding
shas and rewriting claim lines no rebase can ever satisfy; the board's reds stop being a
signal and auto-merge never arms.

## What Changes

- `scripts/check_pr_acceptance.py`: commit-sha freshness stops reddening. A proof's commit
  sha is historical provenance; the acceptance signal is the CI run being green plus the
  tests passing, which the pipeline already enforces. Only a patch-id-bound proof (`at patch
  <id>`, the rebase-stable binding of #6586) is a currency candidate: current after a rebase
  of the same change, stale only when the change itself is edited (#6588 preserved). The
  `tick-stale-head-unflagged` emission sites in `acceptance_verdict` (command+rc path),
  `_run_citation_findings` (run-cited path) and `pr_body_acceptance_findings` (sole-vehicle
  body path) become patch-id-only via a new `_patch_bound_ids` / `_patch_currency_stale`
  helper. `_is_provable_tick` drops the `GIT_SHA` requirement so `(proven: <cmd> rc=0)` with
  no sha is accepted.
- `scripts/check_pr_closing.py`: a pull request's OWN number is no longer an issue claim.
  GitHub shares one number sequence across issues and pull requests, so `#<this PR>` is not
  an issue that exists to be closed; a rebase/chore commit citing it is housekeeping context.
  `claims_in` / `check_squash` accept the pull-request number and discard it from the claim
  set; `main`/`report` read `PR_NUMBER` (already set by scope.yml and pipeline.yml). Every
  real claim (the body's `Issue: #N`, a title ending `(#N)`, a commit closing a DIFFERENT
  issue) is still held to an adjacent close.
- The red-run / unreadable-run / unprovable-tick / unchecked-criterion checks stay blocking —
  the change removes only the sha-freshness and self-claim false reds. No gate is skipped,
  weakened or deleted.
- Regression tests re-lock the sha-freshness tests to the patch-id currency behaviour and add
  the sha-free proof and the self-claim exclusion.

## Benefit

A lane that is only rebased keeps green acceptance and a satisfiable closing gate, so a merge
to `main` stops reddening every open PR's proofs at once. The board's reds reflect the real
signal (CI green + tests + a real unclosed claim) instead of proxy staleness and phantom
self-claims, and lanes stop spending turns re-binding shas.

## Not covered

- The `AGENTS:`/`BASE:` sha-stamp requirement in `check-pr-hygiene` (#6674's third item) is
  not load-bearing for the board reds and stays under #6674.
- Mechanical re-seating of clauses already written against shas is #6579's lane; this change
  stops the requirement, it does not rewrite existing clauses.
- PR #6566 is a genuine umbrella body/commit divergence (its commits close #6549 and #6558
  while its body closes only #6558) — a real content mismatch, not a treadmill false-red; it
  is reconciled as its own work item, not by this gate change.
