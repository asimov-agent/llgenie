## ADDED Requirements

### Requirement: The sole-vehicle PR body gate judges `run=<id>` citations live

A PR body that closes no issue is its own acceptance record (issue #2352). When such a
body ticks a criterion with a canonical `(proven: … run=<id> …)` token, the gate MUST
read the run's LIVE conclusion and head, exactly as the issue-side gate (#2288) does.
A red, unreadable, or unfinished run never clears the tick, and a green run whose head
is neither the measured `--rev` nor an ancestor of it MUST be flagged
`tick-stale-head-unflagged` (#3108/#3265/#3359).

#### Scenario: A failed run cited in a sole-vehicle body reds

- **Given** a PR body whose `## Acceptance criteria` box is `- [x]` with
  `(proven: … run=42191377162)` and the linked live run concluded `failure`
- **When** `check-pr-acceptance body` runs with a `--rev` head
- **Then** the gate exits non-zero with a blocking `tick-cites-red-run` finding naming
  the run id and its live conclusion

#### Scenario: The same body greens when the cited run is green at the measured head

- **Given** the identical body, but the live run concluded `success` at head `e…`
  equal to the measured `--rev`
- **When** `check-pr-acceptance body` runs
- **Then** no blocking finding is raised — the gate reads the conclusion, not the token

#### Scenario: A green run measured at a non-ancestor head is flagged

- **Given** a sole-vehicle body tick citing a run that concluded `success` at a head
  that is not the measured `--rev` nor an ancestor of it, with no structured bound head
  token carrying proof
- **When** `check-pr-acceptance body` runs with `--rev`
- **Then** the gate exits non-zero with blocking `tick-stale-head-unflagged` naming both
  the proof head and the measured head

#### Scenario: An unreadable or unfinished run never clears the tick

- **Given** a sole-vehicle body tick whose cited run id returns no record (unreadable),
  or whose live status is `in_progress`
- **When** `check-pr-acceptance body` runs
- **Then** the unreadable citation is a blocking `tick-run-unreadable` finding and the
  unfinished citation is reported as a non-blocking `acceptance-proven-awaiting-writer`
  item — neither counts as proven
