# Spec: acceptance run-id citation spellings

## ADDED Requirements

### Requirement: every run-id spelling in a proven clause is judged live

`check_pr_acceptance` SHALL detect a CI run id inside a ticked criterion's
`(proven: …)` clause when written as `run=<id>`, `run <id>`, `CI run <id>` or
`run #<id>`. The id SHALL be numeric, bounded to real GitHub run-id width, and
SHALL NOT swallow a neighbouring 40-hex sha or a bare `#<n>` issue cite. Every
detected id SHALL be passed through the existing `live_run_state` judgement —
red conclusion, unreadable record, unfinished run, green run at the measured
head (or an ancestor per #3108), and stale green run — regardless of spelling.
The canonical `run=` form SHALL remain the emitted spelling in findings.

#### Scenario: prose `CI run <id>` citation of a failed superseded run reds

- **Given** five ticked criteria whose `(proven: …)` clauses read
  `CI run 46219794192` at a claimed head `d9eee116`, and the live run
  `46219794192` concluded `failure` at head `cb8cedfc`,
- **when** the gate judges the issue at head `d9eee116`,
- **then** five blocking `tick-cites-red-run` findings name run
  `46219794192`, conclusion `failure` and head `cb8cedfc` — the same findings
  the canonical `run=46219794192` spelling produces.

#### Scenario: all supported spellings reach the same verdict

- **Given** the same ticked criterion with the citation written as
  `run=<id>`, `run <id>`, `CI run <id>` or `run #<id>`,
- **when** the cited run's live conclusion is red,
- **then** the gate emits the blocking red-run finding in every case, and a
  bare issue cite (`#<n>` with no `run` token) or a 40-hex sha is not treated
  as a run id.

#### Scenario: green proof at the measured head or an ancestor stays clean

- **Given** a tick citing `CI run <id>` whose run concluded `success` at the
  measured head, or at an ancestor of it,
- **when** the gate judges the tick at that head,
- **then** no blocking finding is emitted for that criterion.

### Requirement: a green job inside a failed run is job-level proof

When a failed run's proven clause names a job, the blocking finding SHALL name
that job's real id and live conclusion, and SHALL NOT describe the run as
green. A job-level `success` does not clear the tick whose cited run concluded
red.

#### Scenario: the #3170 lint-job claim stays red and names the job

- **Given** a tick claiming `linux / lint job` inside a clause citing a run
  that concluded `failure`, and a job lookup reporting that job as id
  `141211800178` with conclusion `success`,
- **when** the gate measures the tick,
- **then** the blocking red-run finding names job id `141211800178`, its
  conclusion `success`, and the run's LIVE conclusion `failure`.

### Requirement: broadening detection does not weaken the sole-vehicle body gate

The `body` subcommand (PR body as the sole acceptance vehicle, #2352) SHALL
continue to require canonical `run=<id>` or `command + rc=<n> + <sha>` for a
ticked box; it has no live-run lookup, so a prose-only spelling SHALL remain
`acceptance-body-tick-unprovable` there.

#### Scenario: prose-only tick stays unprovable in the body-only gate

- **Given** a PR with no linked issue whose own `## Acceptance criteria` has a
  ticked box carrying `(proven: CI run 46219794192)` and no `rc`/`sha`,
- **when** the `body` subcommand measures that PR body,
- **then** `acceptance-body-tick-unprovable` is emitted — broadening the
  issue-side detector does not make the lookup-less body gate accept prose.
