# Spec Delta: red-head-dispatch

## ADDED Requirements

### Requirement: Four per-PR checks stay one card per pull request

`check-pr-acceptance`, `check-pr-acceptance-body`, `check-pr-commit-checkboxes`, and `check-pr-closing` SHALL each produce one dispatcher row per open pull request. The same step name on two pull requests SHALL NOT collapse to one row. `check-pr-acceptance-body` SHALL NOT be classified as `check-pr-acceptance`.

#### Scenario: two heads fail the same make target

- **Given** two open pull requests whose failed step text contains `check-pr-acceptance-body`
- **When** `plan` builds actions from those rows
- **Then** the result has two actions and two pull-request numbers

#### Scenario: the longer check name wins

- **Given** a failed step whose name contains `check-pr-acceptance-body`
- **When** `match_step` classifies it
- **Then** the check is `check-pr-acceptance-body`

### Requirement: A merged pull request completes its card

A non-done card SHALL be completed when every `PR #N` in its title is merged and the title names at least one such number. A title that also names an open pull request SHALL NOT be completed. A title with no `PR #N` SHALL NOT be completed.

#### Scenario: the only named pull request has merged

- **Given** a running card titled `unblocks PR #3345`
- **And** pull request 3345 is merged
- **When** `stale_merged` is evaluated
- **Then** that card is the completion set

#### Scenario: the title also names an open pull request

- **Given** a card titled with `PR #3345` and `PR #3408`
- **And** only 3345 is merged
- **When** `stale_merged` is evaluated
- **Then** that card is not completed

### Requirement: The tick and the rebase sweep run the dispatcher

The versioned orchestrator tick prompt and the versioned rebase prompt SHALL name `red_head_dispatch.py --apply`.

#### Scenario: both prompts name the command

- **Given** the versioned tick prompt and the versioned rebase prompt
- **When** the files are read
- **Then** each contains `red_head_dispatch.py` and `--apply`
