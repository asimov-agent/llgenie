# Spec delta: rebase-push-live

## ADDED Requirements

### Requirement: a behind pull request is pushed during a live run

The rebase lane MUST rebase and push a pull request whose base is `main` and whose head does not contain the fetched `origin/main`, including when a check run is in progress at the old head. The push MUST use plain `--force-with-lease`.

#### Scenario: a check run is in progress

- **Given** a main-based pull request whose head does not contain the fetched `origin/main`
- **And** a check run is in progress at that head
- **When** the lane classifies it
- **Then** it rebases onto that sha and pushes with plain `--force-with-lease`

#### Scenario: main moves after the push

- **Given** a pull request that was pushed and whose head still does not contain a newer `origin/main`
- **When** the next sweep measures it
- **Then** it is dispatched again

### Requirement: excluded pull requests stay excluded

The lane MUST NOT rebase a draft, a pull request labelled `do-not-merge`, or an engine-chore bump. A head that already contains the fetched `origin/main` MUST be left alone. A stacked pull request whose base is not `main` MUST be replayed onto that base tip.

#### Scenario: the head already contains main

- **Given** a pull request whose head contains the fetched `origin/main`
- **When** the lane classifies it
- **Then** it is not a rebase target
