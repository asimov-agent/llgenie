# The registry-sync brief refuses a checkout that is not the sync PR's head (#3338)

Branch `fix/3338-registry-checkout-fail-loud`, cut from freshly fetched canonical main at
`1acfd50fed43a33eb56b4696eea28287d019a415` (AGENTS.md 1602 lines / 109563 bytes). Closes #3338.

## What was measured

At the cut, `.github/workflows/registry-sync-review.yml:110-117` checked out `chore/registry-sync`
under `continue-on-error: true` and wrote `head=` only on success. `scripts/registry_review.py::brief()`
re-derived the green PR through `sync_pr()` but never compared the store it read with that PR's
`headRefOid`. With a stubbed green PR at `75f103ce18e42830d0a98f3be33b68436235eded` and a checkout at
`1acfd50fed43a33eb56b4696eea28287d019a415`, the old brief returned rc=0, printed `action=review`,
`findings=1224`, and claimed `- read at \`1acfd50fe\` (the sync PR's head when the job checked it out)`.
A swallowed checkout therefore reviewed main's store and could file a green-PR brief over data that
would never land.

## What changed

`brief()` now resolves the FULL checked-out sha (`_full_rev()`) whenever an open sync PR exists and
refuses with `action=refuse` / rc=2 when it differs from `pr['pr']['headRefOid']`. The refusal names
both shas, the branch and the swallowed `gh pr checkout`, writes no review table, and cannot reach the
agent leg or the issue publisher. The `continue-on-error` checkout is kept for the legitimate no-PR
`skip`; a matching head still renders the same store table. The workflow's Brief step captures the
non-zero rc and reason before failing, and the always-on Report prints the reason in the job summary.
The module docstring and workflow header state the same rule.

## Negative control

The new hermetic test was run in `llgenie/test:latest` with
`python -m pytest --noconftest tests/test_registry_review.py -q`: 17 passed with the fix. With only
`scripts/registry_review.py` stashed back to the base sha it failed the swallowed-checkout case —
the old code printed `action=review` and `reason=the sync PR is green` and returned rc=0 — proving the
test catches the bug rather than merely passing on the fixed tree.

## Gates

`make check-workflows`, `make check-wiring`, `make check-docs`, `make lint` and
`make openspec-tasks-check` exit 0 at the fix head. No merge, no push to main, no peer-branch edit.
