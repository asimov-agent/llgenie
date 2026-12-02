## ADDED Requirements

### Requirement: Stale bot scratch refs are swept by a Makefile target

The repository SHALL expose `make stale-ref-scan`, which enumerates every origin ref whose
name is a bot scratch shape (`pr/N`, `prh/N`, `prhead/N`, `ghpr/N`, `live/prN`, `prN`), whose
tip is not an ancestor of the main tip, and which no open pull request heads — printing the
ref, its tip sha and the PR number the name carries. The target SHALL never mutate origin
unless `GC=1` is given, and `GC=1` SHALL refuse to delete anything when the open-PR set
cannot be read.

#### Scenario: A ref off main's chain is listed

- **WHEN** `make stale-ref-scan` runs against origin refs including `pr/2082` with a tip that
  is not an ancestor of `origin/main` and no open PR heads it
- **THEN** the sweep prints `pr/2082` with its tip sha and `PR #2082`

#### Scenario: A ref still on main's chain is never an offender

- **WHEN** a bot-shaped ref's tip is an ancestor of the main tip
- **THEN** the sweep does not list it

#### Scenario: An open PR head is protected

- **WHEN** a bot-shaped ref is the head of an open pull request, even if it is behind main
- **THEN** the sweep does not list it

#### Scenario: gc on an unreadable open-PR set deletes nothing

- **WHEN** `make stale-ref-scan GC=1` cannot read the open-PR set
- **THEN** no ref is deleted and the target exits non-zero
