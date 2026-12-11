# Spec: PR judgment-gate rebase stability

## ADDED Requirements

### Requirement: acceptance currency is the patch-id, never the commit sha

`check-pr-acceptance` SHALL judge a ticked criterion's currency ONLY from a patch-id-bound
proof (`at patch <id>`). A commit sha named in a `(proven: …)` marker — whether as `at head
<sha>`, `rc=<n> <sha>`, a BOUND head token, or a green run's `head_sha` — is historical
provenance and SHALL NOT produce `tick-stale-head-unflagged`, because a rebase rewrites the
head sha and the pre-rebase head is unreachable in the CI checkout. The acceptance signal is
the CI run being green plus the tests passing, which the pipeline already enforces. A
patch-id-bound proof is current after a rebase of the same change and stale only when the
change it binds is edited (#6588).

#### Scenario: a commit-sha proof survives a rebase

- **Given** a ticked criterion whose `(proven: …)` names a commit sha that is neither the
  measured head nor an ancestor of it (a rebase rewrote the head),
- **when** the gate measures the criterion against the live head,
- **then** no `tick-stale-head-unflagged` finding is emitted for that criterion.

#### Scenario: a patch-id proof is current after a rebase of the same change

- **Given** a ticked criterion bound `at patch <id>` where `<id>` is the lane patch-id of the
  change at the measured head,
- **when** the gate measures the criterion,
- **then** the proof is current and no `tick-stale-head-unflagged` finding is emitted.

#### Scenario: a patch-id proof goes stale when the change is edited

- **Given** a ticked criterion bound `at patch <id>` where `<id>` is NOT the lane patch-id of
  the change at the measured head (the change was edited after the proof was measured),
- **when** the gate measures the criterion,
- **then** the blocking `tick-stale-head-unflagged` finding is emitted.

#### Scenario: a command+rc proof with no sha is accepted

- **Given** a ticked criterion whose `(proven: …)` is `<command> rc=<n>` with no commit sha and
  no patch-id,
- **when** the gate measures the criterion,
- **then** the criterion is provable and no `tick-unprovable` or stale-head finding is emitted.

### Requirement: the live-run and evidence rules stay intact

The patch-id-only seam SHALL apply only after the gate has verified that any cited `run=` is
readable and concluded `success`, and that the tick carries replayable evidence. A tick citing
a red, cancelled or unreadable run, a tick whose evidence names neither a run nor a
reproducible command+rc, and an issue-side criterion left unticked SHALL still emit their
blocking findings. No `check-pr-acceptance` step SHALL be skipped or weakened.

#### Scenario: a green-run proof citing a red run still reds

- **Given** a ticked criterion citing a run whose live conclusion is `failure` or `cancelled`,
- **when** the gate measures the criterion,
- **then** `tick-cites-red-run` is emitted and the criterion is not proven, regardless of any
  head or patch-id token.

#### Scenario: an unprovable tick still reds

- **Given** a ticked criterion whose `(proven: …)` names neither a CI run id nor a reproducible
  `<command> rc=<n>`,
- **when** the gate measures the criterion,
- **then** the blocking `tick-unprovable` finding is emitted.

### Requirement: a pull request's own number is never an issue claim

`check-pr-closing` SHALL discard the pull request's OWN number from the claim set before
matching it against adjacent closes. GitHub shares one number sequence across issues and pull
requests, so `#<this PR>` is not an issue that exists to be closed; an `Issue: #<this-PR>`
line or a `(#<this-PR>)` subject in a rebase/chore commit is housekeeping context, not a
promise to close, and SHALL NOT produce a closing finding. Every other claim — the body's
`Issue: #N`, a pull-request title ending `(#N)`, a commit subject ending `(#N)` or an
`Issue: #N` line naming a DIFFERENT issue — is still held to an adjacent `closes`/`fixes`/
`resolves` in the joined squash text and the body.

#### Scenario: a rebase commit citing the PR's own number does not redden

- **Given** a pull request whose rebase/chore commit carries `Issue: #<this-PR>` (or a subject
  ending `(#<this-PR>)`) while its real issue is closed adjacently,
- **when** the gate checks the closing contract with the pull request's number known,
- **then** no closing finding is emitted for the self-reference.

#### Scenario: a real unclosed claim still reds

- **Given** a pull request whose joined text claims a DIFFERENT issue `#N` (an `Issue: #N`
  line or a `(#N)` title) without an adjacent close for `#N`,
- **when** the gate checks the closing contract,
- **then** the blocking closing finding is emitted for `#N`, unchanged from the current
  behaviour.
