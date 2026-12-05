## ADDED Requirements

### Requirement: census-pointer-survives-the-squash

`make check-architecture-census` SHALL additionally require the `measured at <sha>` pointer named by
`docs/ARCHITECTURE.md` to be reachable from `refs/remotes/origin/main` (or `origin/HEAD`) whenever
that remote-tracking ref exists, and SHALL report a pointer that is an ancestor of `HEAD` but not of
`origin/main` as an orphaned branch head, naming the sha. Where the checkout carries no
`origin/main` ref, the rule SHALL be skipped rather than reported.

#### Scenario: a pointer main cannot reach reds naming the sha

- **Given** a scratch git repository whose `origin/main` ref points at the base commit
- **And** whose doc's `measured at <sha>` names the branch head, which is an ancestor of `HEAD` but not of `origin/main`
- **When** `python3 scripts/check_architecture_census.py check` runs
- **Then** it exits non-zero and names that sha as a pointer `origin/main` does not contain
- **Test:** `tests/test_architecture_census.py::test_a_pointer_main_cannot_reach_reds_naming_it`

#### Scenario: the same pointer passes once main contains it

- **Given** the same repository, after the branch head is replayed into a commit main now points at
- **When** the gate runs with `origin/main` naming that commit
- **Then** it exits 0 and reports the census measured at that pointer
- **Test:** `tests/test_architecture_census.py::test_a_pointer_origin_main_contains_passes`

#### Scenario: a checkout without origin/main skips the rule

- **Given** a scratch repository with no `refs/remotes/origin/main`
- **When** the gate runs on a doc whose pointer is an ancestor of `HEAD`
- **Then** the reachability rule reports nothing and the census is judged on its counts alone
- **Test:** `tests/test_architecture_census.py::test_no_origin_main_ref_skips_the_reachability_rule`
