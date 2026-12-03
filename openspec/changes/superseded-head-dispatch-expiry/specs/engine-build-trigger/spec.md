# Engine-build trigger — a dispatch queued for a superseded head is expired by the trigger

## ADDED Requirements

### Requirement: the trigger expires producer dispatches queued for a superseded head of its own branch

Before joining the global `engine-build-push` group, `scripts/engine_build_trigger.py check` reads the
`engine-build` workflow's own run list (paged, bounded by `LIST_FALLBACK_PAGES`, issue #5044/#5045),
selects the dispatches still waiting (status `queued` OR `pending` - the measured backlog of 91 stale
engine-build runs on 2026-12-03 spelled every one of them `pending`) whose head branch is the trigger's
branch and whose head sha is not the head the trigger is running for, and cancels each of them. The
classification is printed in the trigger
verdict. Membership is decided by branch + head sha, never by queue position (issue #5053).

#### Scenario: a push replaces the head and the old head's dispatches are still queued

Given a pin-bump PR whose trigger runs for head `H2` of branch `fix/x`
When the `engine-build` run list carries queued dispatches of branch `fix/x` at head `H1`
Then `check` cancels each of those runs (`gh run cancel <id> --repo <repo>`)
And the verdict names them: `expired <n> dispatch(es) queued for superseded head(s) of fix/x`
And the run ids, the superseded head shas and their creation times are named in the output

#### Scenario: the current head's dispatches are never touched

Given the same trigger run for head `H2`
When a queued `engine-build` dispatch carries head sha `H2`
Then that dispatch is not cancelled (the live head's work is the work the trigger is waiting on)

#### Scenario: dispatches of another branch are never touched

Given the same trigger run for branch `fix/x` at head `H2`
When a queued `engine-build` dispatch carries a different head branch (or no head branch)
Then it is not cancelled (a lane cannot expire another lane's queue entry)

#### Scenario: a run waiting in the group is read whatever GitHub spells its status

Given an `engine-build` run list where a superseded head's dispatch reports `status: "pending"` (the
spelling every one of the 91 measured backlog rows used) instead of `queued`
Then that dispatch is still in the roster the expiry cancels
And a roster keyed on a single status word is a finding, not a clean queue (#5036)

#### Scenario: dry-run names the superseded dispatches without cancelling them

Given `check --dry` on a branch with queued dispatches at a superseded head
Then the superseded runs are printed in the plan
And no `gh run cancel` call is made

#### Scenario: a cancel refused because the run already concluded is classified, not failed

Given a superseded queued run whose `gh run cancel` answers that the run is already completed (the
phantom class recorded in issue #2600)
Then the roster records that run as `already-concluded`
And the trigger's exit status is not reddened by that refusal

#### Scenario: the trigger's own dispatches are cancelled when the head moves

Given a PR whose trigger dispatched cells for head `H1`, then a push moves the head to `H2`
And the `H1` dispatches are still queued with zero jobs
When the trigger runs for `H2`
Then the `H1` dispatches are cancelled before the `H2` wave is dispatched
And no replacement dispatch for a superseded head is ever queued by this run
