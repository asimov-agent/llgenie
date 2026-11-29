# Issue-bot forced dispatch

## ADDED Requirements

### Requirement: a live vehicle turns a forced cap hit into a skip

When `dispatch()` is called with `force_issue=<n>` and the cap is at or above its
limit, the dispatcher SHALL first check the issue thread and the remote lane
namespace for a live vehicle. A live vehicle is any of: a remote branch named
`agent/issue-<n>` or `agent/issue-<n>-…`; an unexpired `bot-claim:` implementer
marker whose run is still live; or a comment matching `BOT … working on #<n> ·
branch <ref>` with a non-`none` branch, dated within the claim TTL.

#### Scenario: forced issue with a live claim at the cap

- **WHEN** 22 bot-shaped PRs were opened on the UTC day, cap = 3, and issue #3302
  carries a live `branch agent/issue-3302-scanner-pin-test` claim
- **THEN** `dispatch()` returns `action=skipped-forced`, `reason=live-vehicle`,
  prints exactly one line beginning `skip-reason=live-vehicle`, prints no
  `::error::`, and does not comment, claim or write `issue.md`

#### Scenario: workflow accepts the skip verdict

- **WHEN** the decision step reads `action=skipped-forced` from the dispatcher
- **THEN** it writes `dispatch=false` and `verdict=skipped-forced` to the step
  output and exits 0, without the forced-at-cap `::error::`

### Requirement: a genuinely absent vehicle still fails loudly

The dispatcher SHALL refuse an explicit forced dispatch at the cap when the issue has no
live lane branch, no live implementer claim and no fleet branch claim. It SHALL print exactly
one machine-readable `refusal-reason=cap` line naming the issue, the bounded cap and the raw
match count, then exit nonzero so the workflow cannot conclude green without a vehicle
(issue #3116).

#### Scenario: forced issue with no vehicle at the cap

- **WHEN** the cap is reached and the forced issue has no lane branch, no claim
  and no bot-claim marker
- **THEN** `dispatch()` prints one `refusal-reason=cap issue=<n>` line naming the
  bounded cap, and raises `SystemExit` with a nonzero code

### Requirement: the cap count is explicit and bounded

The dispatcher SHALL print one `cap-state=` line with the limit, the raw match count, the
bounded reported count and the window on every dispatch, and SHALL use the bounded value in
every human-facing cap message. The configured cap value SHALL remain unchanged.

#### Scenario: 22 matching PRs against a cap of 3

- **WHEN** `count()` returns 22 for the UTC day
- **THEN** every cap message reports `3/3`, never `22/3`, and one
  `cap-state=limit=3 matched=22 reported=3 window=utc-day` line is printed;
  `MAX_PER_DAY` remains 3

## REMOVED Requirements

None. The #3116 loud-fail rule and the #3121 `blocked` guard are unchanged for a
forced issue whose vehicle is genuinely absent.
