# The stale-branch report proves other vehicles and names the residue (#3448)

At `origin/main@fc04919b1a871115fed5d74dfab367609c4a5d37`, issue #3448 measured 44 aged branches
ahead of main with no PR: 28 `agent/issue-<n>-*` second vehicles shipped under a differently-named
PR, and 16 branches with no issue-number vehicle awaiting an OWNER disposition. The daily report
printed all 44 as `unreachable — kept (commits not in main, PR NONE)`, so a delivered second vehicle
and live residue were indistinguishable.

`scripts/stale_branch_cleanup.py` now requires POSITIVE proof before it calls a branch delivered:
the issue number in the branch name must be named by a commit already on main, and that commit must
change at least one path changed by the branch tip. An issue number alone, or a compare status alone,
never proves delivery. Unproved aged ahead-of-main/no-PR branches are reported as
`unproved-residue (ahead-of-main / no-PR / no-delivery-proof)` with a count, head sha, age and an
explicit owner-disposition note — `no issue-number vehicle` for the 16, `no delivery proof for issue
#<n>` for a named but unproved second vehicle. Open-PR and younger-than-threshold branches are never
candidates and never residue. Default remains report-only with `0 deleted`; `APPLY=1` (the Makefile's
`--apply` spelling) is still the sole mutating form.

Verified: `tests/test_stale_branch_cleanup.py` 17 passed with the fix; the same tests against the
unmodified `origin/main` script gave 7 failed / 10 passed, so the new predicate is proven to catch
the old shape. `make check-orphan-commits`, `make check-docs`, `make check-workflows`,
`make check-wiring`, `make openspec-validate NAME=stale-branch-delivery-proof` and
`make lane-preflight` were run on this branch. No branch, worktree, baseline or `main` ref was
mutated.
