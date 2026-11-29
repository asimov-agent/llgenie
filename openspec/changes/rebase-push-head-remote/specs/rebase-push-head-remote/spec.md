# Spec delta: rebase-push-head-remote

## ADDED Requirements

### Requirement: a red gate still publishes the rebase

The rebase bot MUST force-with-lease push a completed rebase to the pull request's head remote when a structural gate fails. It MUST record that red. It MUST NOT push `main`.

#### Scenario: the structural gate fails after a clean rebase

- **Given** an open pull request whose rebase onto `main` applies cleanly and whose structural gate then fails
- **When** the rebase bot finishes that rebase
- **Then** the head remote's branch equals the rebased HEAD and the red is recorded

### Requirement: the push target is the head repository

The lane MUST push a fork-headed pull request to the fork remote and an upstream-headed pull request to the upstream remote. The rebase is not done until `git ls-remote` on that remote equals the rebased HEAD.

#### Scenario: the head repository is a fork

- **Given** an open pull request whose head repository is a fork
- **When** the lane publishes the rebase
- **Then** the force-with-lease push goes to that fork and not to the canonical origin
