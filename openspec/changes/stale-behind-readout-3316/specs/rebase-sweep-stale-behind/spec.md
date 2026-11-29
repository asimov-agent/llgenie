## ADDED Requirements

### Requirement: Every stale-behind PR is measured and named at read time

The rebase sweep SHALL emit one `deferred=stale-behind` line for each open PR that is at least
`STALE_BEHIND_MIN` commits behind `main` and has no live check-run at its head. Each line SHALL
carry the PR state, live head sha, measured `behind_by`, GraphQL `mergeStateStatus`, the `main`
sha measured at read time, the live-run count, the head repository, a UTC timestamp, and a named
`next-owner` and `next-event`. The measurement SHALL be made against the live API at read time,
never copied from an earlier audit. The scan SHALL cover every open PR before the decision loop
returns at its first pick. A fork head whose branch is absent from the base repo SHALL be
re-measured by its immutable head sha and reported, never pushed to a different remote.
(`rebase_bot_sweep.py`, issue #3316)

#### Scenario: Two stale PRs both appear when the decision picks the first

- **WHEN** two unowned PRs are each behind by at least the threshold and the decision loop picks
  the older one for rebase
- **THEN** stdout carries one `deferred=stale-behind` line for each PR, including the one created
  after the decision's early return

#### Scenario: A fork head is measured by sha

- **WHEN** the base repo's `compare` for the fork's head branch is unreadable but the head sha
  resolves
- **THEN** a readout line is emitted with that head sha and `head-repo` of the fork, and no push
  is attempted

### Requirement: The readout is read-only and never invents a deferral

The readout SHALL be computed independently of `outcome()`, SHALL NOT claim, post or push, and
SHALL NOT rebase a PR solely because it is MERGEABLE or stale. A live bot-claim, an active
landing task, a head behind by less than the threshold, or a check-run whose status is not
completed at the live head SHALL suppress the line. A failed or unreadable API response SHALL
produce no line rather than a guessed deferral. (`rebase_bot_sweep.py`, issue #3316)

#### Scenario: A claimed PR produces no stale deferral

- **WHEN** a stale PR's thread carries an unexpired `bot-claim:` marker
- **THEN** no `deferred=stale-behind` line is emitted for it, while an otherwise identical
  unclaimed stale PR still gets one

#### Scenario: An in-flight check-run suppresses the deferral

- **WHEN** the PR's head has a `queued` or `in_progress` check-run
- **THEN** no stale-behind line is emitted, because a rebase decided then would cancel the run
  that decides the PR (#3257)

#### Scenario: A failed comparison is not a stale deferral

- **WHEN** `compare` for a PR fails and no sha fallback is readable
- **THEN** no `deferred=stale-behind` line is emitted for that PR and the sweep continues

### Requirement: The deferral reaches the board without chat history

The sweep record SHALL copy every `deferred=stale-behind` line verbatim into the persisted sweep
artifact and SHALL report the count as `stale-behind=N` on the fixed first line. The workflow
SHALL route the sweep's stdout lines into that artifact, so a reader of the board sees the named
next owner and next event without reconstructing a finished CI run's log. A stale-behind
deferral SHALL NOT be represented as landed, claimed or rebased. (`rebase_sweep_record.py`,
`rebase-bot.yml`, issue #3316)

#### Scenario: The artifact preserves the handoff

- **WHEN** the sweep emits a stale-behind line with `next-owner` and `next-event`
- **THEN** the record artifact contains that exact line and its first line reads
  `stale-behind=1`, while no claim or rebase is posted for the deferred PR
