# Spec: acceptance provenance resolution

## MODIFIED Requirements

### Requirement: only a bound head token can flag the live head

`check_pr_acceptance` SHALL treat a ticked criterion's `(proven: …)` head as the current head
when that head equals the measured `--rev` sha or is an ancestor of it (issue #3108). When the
proof head is stale, the criterion MAY pass only if the marker binds the measured head with a
structured head token — `head=<sha>`, `live_head=<sha>`, `proven_head=<sha>`, `at head <sha>`, or
the `rc=<n> <sha>` measurement pair. A 7–40-hex token appearing only in PROSE inside the marker
SHALL NOT flag the live head: it is not evidence that the criterion was re-measured there.

#### Scenario: prose mention of the live head cannot launder a command proof

- **Given** a ticked criterion whose `(proven: …)` binds an old, non-ancestor head via `head=<sha>`
  and `rc=<n> <sha>`, and whose prose says it was rebased onto the measured head but not re-run,
- **when** the gate measures the criterion against the live head,
- **then** the blocking `tick-stale-head-unflagged` finding is emitted.

#### Scenario: prose mention cannot replace a green run's live head

- **Given** a ticked criterion citing a `run=<id>` that concluded `success` at a non-ancestor head,
  with the live head mentioned only in the marker's prose,
- **when** the gate measures the criterion,
- **then** the blocking `tick-stale-head-unflagged` finding is emitted; the run's LIVE `head_sha`,
  not a marker token, is the cited run's evidence.

#### Scenario: sanctioned bound flags still pass

- **Given** a stale proof whose marker binds the live head with `live_head=<sha>` or
  `at head <sha>`, or a command+`rc`+`sha` tick whose bound sha is the live head,
- **when** the gate measures the criterion,
- **then** no stale-head finding is emitted, preserving the #3108 ancestor/flag rule.

#### Scenario: live-run conclusion rules are unchanged

- **Given** a tick citing a red, cancelled, or unreadable run, whatever its marker says,
- **when** the gate measures the criterion,
- **then** the blocking #2288 finding for that run is still emitted; no check is skipped or weakened.
