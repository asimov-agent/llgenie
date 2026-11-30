# Tasks — stale-branch-delivery-proof

- [x] Extend `scripts/stale_branch_cleanup.py` with a positive different-PR delivery predicate
      (branch issue number named by a main commit + at least one shared changed path); only positive
      proof moves a branch to `WOULD-DELETE`.
- [x] Add the named `unproved-residue` class with a count, head sha, age and an explicit
      owner-disposition note for every residue row (no issue-number vehicle / no delivery proof).
- [x] Keep deletion consent-gated: report-only default, `APPLY=1`/`--apply` the only mutating
      spelling, never delete an open-PR or younger-than-threshold branch.
- [x] Add tests in `tests/test_stale_branch_cleanup.py`: positive delivery through a different PR,
      negative controls for an open PR and a <3d branch, and unproved/no-path residue.
- [x] Prove the new predicate catches the old shape: run the new tests against the unmodified
      script, count the failures, restore the fix, count zero.
- [x] Record the change in `agent-wiki/YYYY-MM-DD-stale-branch-delivery-proof.md` and `CHANGES.md`,
      then run `make openspec-validate NAME=stale-branch-delivery-proof`, `make openspec-tasks-check`,
      `make check-docs`, `make check-orphan-commits` and `make lane-preflight`.
- [x] Tick the acceptance criteria in issue #3448 with named commands and the origin/main sha, and
      open one ready-for-review PR closing #3448 (never draft, never merged).
