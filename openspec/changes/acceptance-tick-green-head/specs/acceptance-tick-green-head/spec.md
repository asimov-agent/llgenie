## ADDED Requirements

### Requirement: A write-back refuses to tick criteria on an issue whose open closing PR head is red

The live acceptance write-back SHALL read the issue's open closing PRs before it ticks anything, and SHALL refuse the write-back when the current head of any such PR has a completed check-run concluding `failure`, `cancelled` or `timed_out`. The refusal SHALL name the PR number, the head sha and each red check-run (its name and id).

#### Scenario: a completed red run at the closing PR head blocks the tick

- **Given** issue 42 has an acceptance section with three `- [ ]` criteria
- **And** PR 7 is open, its body carries `closes #42`, and its head `abc1234` has a completed check-run `linux / lint` concluding `failure`
- **When** `acceptance_writeback.py writeback --issue 42 --proven 1,2 --verdict-ref 'reviewer=rr head=abc1234 comment=180'` runs
- **Then** the command exits with a `BodyError` naming `pr 7`, `abc1234` and `linux / lint`
- **And** no `PATCH` to the issue body is issued (the seam's call log shows no write)

#### Scenario: an in-flight run is not a red

- **Given** the same issue and PR, with the only check-run at the head concluding `in_progress`
- **When** the write-back runs with a verdict-ref that proves its cited runs green
- **Then** the guard does not fire and the criteria tick exactly as the verdict proved

#### Scenario: an issue with no open closing PR is guarded by its own proof only

- **Given** issue 42 whose body carries an acceptance section and no open PR whose body closes it
- **When** the write-back runs with a verdict-ref naming a head sha and green runs
- **Then** the guard issues no refusal and the tick lands

### Requirement: The vehicle guard reads the latest attempt of each check-run

The guard SHALL consider, per check-run name, only the newest attempt at the head, so that a re-evaluated green attempt does not keep an older failed attempt red.

#### Scenario: a superseded failed attempt does not hold the tick

- **Given** head `abc1234` with two attempts of check `scope/check-pr-acceptance`: an older one concluded `failure`, a newer one concluded `success`
- **When** the guard reads that head
- **Then** no red is reported and the write-back proceeds
