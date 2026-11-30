# The architecture docs now name registry-sync-review's refusal path (#3483)

## What changed

Measured at freshly fetched canonical `origin/main=de3a0b22483a769fd81e4eb7278bc286b1bb6649`
(AGENTS.md 109563 bytes / 1602 lines, re-read in the worktree before the first edit). The dispatch
anchor `ebb9c57bbdf46e64f97ce45542608748c6827ab3` is an ancestor of that tip, not the tip itself.

`scripts/registry_review.py::brief()` (`:323-344`) resolves the full checked-out HEAD with
`_full_rev()` whenever an open sync PR exists and returns `action=refuse` / rc=2 on a mismatch with
that PR's `headRefOid`, naming both shas, writing no review table and reaching neither the agent leg
nor the issue publisher (issue #3338). The workflow header (`.github/workflows/registry-sync-review.yml:16-22`),
the module docstring (`:8-16`) and `tests/test_registry_review.py:315` already state that rule. The
two governing docs did not: `docs/ARCHITECTURE.md` (Bot table row, the make-target paragraph and the
unit-test paragraph) and `docs/BOTS.md` (the registry-sync-review paragraph) named only the old
two-valued `action=review|skip` contract; grep for `action=refuse` returned zero in both.

This doc-only change adds the third outcome to all four rows: an open PR's `headRefOid` differing
from the full checked-out HEAD (a swallowed `gh pr checkout` under `continue-on-error`) is a refusal,
not a `skip` or a `review`. The existing `skip` (missing/red/pending PR), `review` (green buckets with
a matching head), `action == 'review'` secret gate and table semantics stay verbatim. No workflow,
script, test or agent instruction was touched.

## Why

The row is the written contract a reader uses to predict a dispatch. With only `review|skip`, a
mismatched checkout — exactly the case #3338 fixed — was invisible: the doc promised a review or a
skip where the code returns rc=2 and files nothing. A firing change→note row for #3338 is not the
same thing as updating the doc that defines the gate; a dated note for the code change already exists
(`agent-wiki/2026-11-29-registry-sync-checkout-head-match-3338.md`) and is referenced here rather
than duplicated.

## Proof and scope

- Re-measured at the fetched tip before editing: `git grep -n 'action=refuse' docs/ARCHITECTURE.md
  docs/BOTS.md` -> no match; `brief()` at `:323-344` -> the refusal and rc=2.
- After the edit, `grep -c 'action=refuse' docs/ARCHITECTURE.md docs/BOTS.md` is non-zero for both.
- `make -s lint check-docs check-wiring check-pr-authors check-issue-bodies check-pr-hygiene` run at
  the branch head; the head sha and result are recorded in the vehicle PR.
- Scope is docs only (`docs/ARCHITECTURE.md`, `docs/BOTS.md`, this note, its one-row fragment and the
  rendered `CHANGES.md`); the #3338 gate itself belongs to `llgenie-ci-pipelines-maintainer` and is
  already merged (#3343). The separate #3480 row is a different gate and is not addressed here.
