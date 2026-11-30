# Stale-branch delivery proof — fold/sync second vehicles have positive evidence

## ADDED Requirements

### Requirement: a second vehicle is delivered only on positive proof

`stale_branch_cleanup` recognises a branch with no PR of its own as delivered under a different PR
vehicle only when the issue number in its branch name is named by a commit already on the default
branch AND that commit changes at least one path changed by the branch's tip. A compare status of
`ahead`/`diverged` alone is never proof of delivery.

#### Scenario: an issue-number branch was shipped through a different PR

Given an aged branch `agent/issue-2131-<name>` whose own PR list is empty and whose tip is ahead of main
When a main commit names `#2131` and changes a path also changed by the branch tip
Then the report prints `WOULD-DELETE` with evidence naming the issue, the main commit and the shared path
And the branch is not counted in the residue class

#### Scenario: a main commit names the issue but no path matches

Given an aged issue-number branch with no PR and a main commit naming that issue
When that commit changes no path shared with the branch tip
Then the report prints an `unproved-residue` row with the branch, head sha, age and an owner-disposition note
And the branch is never a deletion candidate

### Requirement: unproved residue is a named class with a count

The report's summary names `unproved-residue (ahead-of-main / no-PR / no-delivery-proof)` with the number
of such branches. Each residue row carries the head sha, age, and an explicit owner-disposition note —
`no issue-number vehicle` for the 16 owner-disposition branches, or `no delivery proof for issue #<n>`
for an issue-number branch whose delivery was not proved.

#### Scenario: a branch ahead of main with no PR and no proof

Given an aged branch ahead of main with `PR NONE` and no delivery proof
When the daily report runs
Then it prints one `unproved-residue` row with sha, age and an owner-disposition note
And the summary count matches the number of those rows

#### Scenario: no generic unreachable row is left for a proved branch

Given an aged branch with positive different-PR delivery proof
When the daily report runs
Then no `unreachable — kept (commits not in main, PR NONE)` row names that branch

### Requirement: every deletion stays consent-gated

The default run is report-only and prints `0 deleted`; only `APPLY=1` (the Makefile's `--apply`
spelling) mutates. A branch with an open PR, or younger than the age threshold, is neither a
candidate nor residue and is never deleted even under `APPLY=1`.

#### Scenario: an open PR with available delivery proof is kept

Given an aged issue-number branch with an open PR and matching main-commit proof
When the report runs with `--apply`
Then the branch is kept as a live vehicle and `0 deleted` is printed
And no `WOULD-DELETE` row names it

#### Scenario: a young branch with available delivery proof is kept

Given a branch younger than the threshold whose issue is named on main with a shared path
When the report runs with `--apply`
Then the branch is kept as younger than the threshold and `0 deleted` is printed

## MODIFIED Requirements

### Requirement: `stale_branch_cleanup` keeps a branch with undelivered commits

A branch with commits not in main and no delivery evidence is still never deleted.

#### Scenario: the old generic keep row becomes named residue

Given a branch with commits not in main, no PR and no delivery proof
When the report runs
Then it is reported as `unproved-residue` instead of the generic `unreachable — kept` row
And no deletion is attempted in report-only mode
