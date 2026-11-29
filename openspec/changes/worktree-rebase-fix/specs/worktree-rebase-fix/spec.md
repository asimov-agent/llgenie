# Spec delta: worktree-rebase-fix

## ADDED Requirements

### Requirement: the worktree is pushed onto main

The rebase lane MUST rebase the worktree for a main-based pull request onto the fetched `origin/main` and MUST push that head to the pull-request branch. The worktree MUST be left on the pushed head.

#### Scenario: the pull request is behind

- **Given** an open pull request whose base is `main` and whose head does not contain the fetched `origin/main`
- **When** the lane rebases its worktree
- **Then** the worktree head is pushed to the pull-request branch and the worktree stays on that head

### Requirement: a red check does not withhold the rebase push

The lane MUST push the rebase when `check-docs` or unit is still red, MUST record that red, and the owning lane MUST fix it on the same branch and push again. A dirty worktree MUST be reported and MUST NOT be reset.

#### Scenario: unit is red after the rebase

- **Given** a rebased worktree whose unit check is red
- **When** the lane finishes the rebase
- **Then** the rebase is pushed and the red is handed to the owning lane to fix on that branch
