# Spec delta: rebase-when-behind

## ADDED Requirements

### Requirement: a behind pull request is rebased

The rebase lane MUST treat a pull request whose base is `main` and whose head does not contain the fetched `origin/main` as a rebase target, including when `mergeStateStatus` is `BEHIND`. A head that already contains that sha MUST be left alone.

#### Scenario: the head is behind main

- **Given** a pull request whose base is `main` and whose `mergeStateStatus` is `BEHIND`
- **When** the lane classifies it
- **Then** it is a rebase target

#### Scenario: the head already contains main

- **Given** a pull request whose head contains the fetched `origin/main`
- **When** the lane classifies it
- **Then** it is not a rebase target

### Requirement: excluded pull requests stay excluded

The lane MUST NOT rebase a draft, a pull request labelled `do-not-merge`, or an engine-chore bump. A stacked pull request whose base is not `main` MUST be replayed onto that base tip and MUST NOT be rebased onto `main`.

#### Scenario: a stacked pull request

- **Given** a pull request whose base is not `main`
- **When** the lane updates it
- **Then** the target is that base's tip
