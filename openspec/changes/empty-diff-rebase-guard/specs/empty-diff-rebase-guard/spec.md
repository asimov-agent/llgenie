# Spec delta: empty-diff-rebase-guard

## ADDED Requirements

### Requirement: a rebase that collapses a pull request to an empty diff fails

The rebase path MUST compare the pull request's commit count and changed-file count before and after the rebase, both measured against the same base ref. When the pre-rebase count is non-zero and the post-rebase commit count or changed-file count is zero, the rebase MUST be treated as FAILED: no `git push --force-with-lease` is performed, and the PR comment MUST quote the measured before/after counts.

#### Scenario: the rebase replays to an empty tree

- **Given** a pull request whose fetched head is 2 commits and 18 files ahead of the base
- **When** the rebase finishes with HEAD equal to the base (0 commits, 0 files)
- **Then** the guard reports `2c/18f -> 0c/0f`, classifies the rebase as FAILED, and the bot does not push

#### Scenario: the changed-file count collapses but commits remain

- **Given** a pull request whose rebased HEAD has commits but an empty diff against the base
- **When** the guard measures the after counts
- **Then** the zero file count is a FAILED rebase with both counts quoted

### Requirement: a preserved diff is not affected

The guard MUST accept a rebase whose post-rebase commit count and changed-file count are both non-zero, and MUST report the measured before/after counts so the comparison is auditable.

#### Scenario: a normal rebase keeps its content

- **Given** a pull request whose fetched head is 1 commit and 9 files ahead of the base
- **When** the rebase finishes with 1 commit and 9 files ahead of the base
- **Then** the guard reports OK with `1c/9f -> 1c/9f` and the push proceeds

### Requirement: the empty outcome is resolved on the existing vehicle

When the rebase did collapse a PR, the owning lane MUST decide from the tree whether the change already landed on the base or was dropped, and MUST resolve it on the PR's existing vehicle: close with the landing sha and the file that carries it, or restore the commits at the new head with their original authors. No second pull request is opened for that issue.

#### Scenario: the change already landed on main

- **Given** an empty-rebased PR whose notes, spec and rule text are already present in the base tree
- **When** the lane resolves the vehicle
- **Then** the PR is closed with the landing sha and the carrying file quoted on its thread, and no second PR is opened

#### Scenario: the rebase dropped the commits

- **Given** an empty-rebased PR whose contribution is absent from the base tree
- **When** the lane resolves the vehicle
- **Then** the original commits are restored at the new head with their original authors and pushed to the PR's own head ref with plain `--force-with-lease`
