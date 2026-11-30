# openspec-change-preflight

## ADDED Requirements

### Requirement: the would-be PR body is checked for OpenSpec presence before the push

`bot_preflight` MUST surface the `check-pr-openspec-change` verdict (issue #1807) for a bot-authored branch before a PR is opened, using `check_pr_hygiene.pr_openspec_change_findings` — the same entry point CI's gate uses, including its bot-range scope. With a supplied prospective body (`--body-file`), a product-code range that neither adds a file under `openspec/changes/` nor names an active change in a parseable `OPENSPEC: <name>` line MUST be refused with a non-zero exit, and the finding MUST name the gate, issue #1807 and the remedy. The verdict MUST be silent for a docs-only/regen range and for a human-only range, mirroring CI's scope, and MUST NOT alter the CI gate itself.

[comment]: # (AC / how to verify: the new negative-control test reds on the pre-fix tree (AttributeError / exit 0) and passes on the fixed one.)

#### Scenario: a bot range with product code and no OpenSpec signal is refused

- **Given** a bot-authored branch whose diff changes product code and adds no `openspec/changes/` file
- **And** its prospective body carries no `OPENSPEC: <active-name>` line
- **When** `bot_preflight.main` is called with `--body-file` naming that body
- **Then** it exits non-zero and prints an `openspec-change` finding naming `check-pr-openspec-change`, issue #1807, and both remedies (`make openspec-new NAME=<name>` or an `OPENSPEC:` line)

#### Scenario: the same range with an active OPENSPEC reference passes

- **Given** the same bot-authored branch and a prospective body carrying `OPENSPEC: <name>` for an active change
- **When** `bot_preflight.main` is called with that `--body-file`
- **Then** no `openspec-change` finding is emitted and preflight exits 0

### Requirement: the pre-body warning stays loud and non-blocking

A bot-authored branch whose prospective body has not been supplied MUST still print a `WARN` naming `check-pr-openspec-change` and issue #1807, and MUST exit 0 — the existing pre-body contract of `check-pr-sync-line` and `check-pr-agents-line`.

[comment]: # (AC / how to verify: the new no-body warning test asserts WARN, the gate name and issue #1807 in stderr, and exit 0.)

#### Scenario: no body file yet

- **Given** a bot-authored branch that would trip the OpenSpec-presence gate
- **When** `bot_preflight.main` is called with no `--body-file`
- **Then** stderr carries `WARN`, `check-pr-openspec-change` and `#1807`, and the exit code is 0
