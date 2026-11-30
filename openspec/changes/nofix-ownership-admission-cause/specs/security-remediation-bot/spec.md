## ADDED Requirements

### Requirement: The bot skips container findings it cannot place

The remediation bot SHALL select the oldest OPEN issue carrying all select labels **except** a
finding labelled `component:container`, which has no editable pin in this tree. The skipped issue
SHALL be named in the bot's output with the reason that republish is an owner decision. The bot
SHALL NOT select `no-fix-available` findings as fixable. (`security-bot`, issue #3319)

#### Scenario: An older container finding is passed over

- **GIVEN** an older `component:container` finding and a newer editable Python finding, both
  `auto-fixable`
- **WHEN** `select()` picks the next issue
- **THEN** the newer editable issue is returned and the older one is named as skipped

### Requirement: Orphaned HIGH findings are observed and claimed with a fix path

The issuer SHALL provide an `ownership` command that lists OPEN `severity:high` findings with zero
comments, no linked PR and no milestone, and SHALL claim each such finding with a comment naming a
concrete republish vehicle and the owning file. Claims SHALL be idempotent by a SHA+issue marker
and SHALL NOT mutate a finding that already has a comment, PR or milestone. (`security-issues`,
issue #3319)

#### Scenario: An orphan is claimed exactly once

- **GIVEN** two orphaned HIGH findings and one finding with a milestone
- **WHEN** the ownership observation claims with a named vehicle
- **THEN** only the two orphans receive a claim comment carrying the vehicle, marker and fix path,
  and a second run at the same sha claims nothing
