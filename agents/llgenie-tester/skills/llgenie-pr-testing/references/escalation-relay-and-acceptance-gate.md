# Escalation relay, claim collisions, and the acceptance-gate cascade

Verified on issue #3132 / PR #3136 at head `03453dd3322941756deb224ebc1542dc1bb1c1b7`, main `91c4b1c94ad4d2620c325675bd63deb2b2a399c0`, and on the #3138 live-leg dispatch at 15:02Z.

## A stale API snapshot is not a stalled lane

A planner escalation may state "no branch, no PR" from a snapshot taken minutes earlier. Re-read live state before relaying any "push now" demand: an ack carrying no new state is noise. In #3132 the owner branch and PR #3136 were pushed between the planner's 14:46Z check and the tester's check. Relay the NEW demand (the red gates), not the obsolete one.

## Check for a bot-claim before posting your own claim

Read the issue's comments before claiming: a `bot-claim:` comment outranks your plan. On #3138 the implementer claimed at 15:02:04Z with run `46157686232`; the tester claimed at 15:02:40Z, 36 seconds late. Correct the mistake on-record and state the lane split explicitly (implementer owns the harness; tester owns the live legs only). A DM to the other lane can be blocked by `gateway.bot_loop_guard.max_hops` — the correction must therefore live in the issue thread, not in a DM.

## No competing vehicle when the owner lane already has one

Finding the owner worktree's branch on the remote is decisive: do not push your own fix branch or open a PR. The acceptance gate also refuses a closing PR whose criteria are unticked, so a tester PR could only go green by self-ticking. Keep any local proof branch unpushed; it is a proof artifact, not a vehicle. Say plainly that the fix belongs to the other lane.

## The acceptance-gate cascade and its skipped stage

When `check-pr-acceptance` reddens, its workflow does not publish the scope decision artifact. The dependent CI job then skips the very stage the change needs — here `ci-images`, despite ci-scope explicitly logging `job=ci-images run`. Read the ci-scope log to distinguish a deliberate waiver from a cascade: `[ci-scope] job=ci-images run` means the skip is NOT a decision, and the image is unvalidated at that head. State the skip explicitly in the verdict.

## Quote the failing job's own log before any verdict

For a red PR, read both failing jobs' logs and quote their exact error lines. In #3136: guard job logged `the PR body declares 4 acceptance items but the range's commit text carries only 0 ticked - [x] boxes`; scope job logged `[check-pr-acceptance] 8 violation(s)` with an unticked criterion mirrored from issue to PR body. A run-level `in_progress` (with e.g. `linux / unit` still running) means no verdict at all — do not arm on red.

## Live-leg verification is gated on a published fixed image

For a bot-leg issue, the two proof runs must execute against an image built from a main sha that actually carries the fix. Check `mergeCommit`, `mergedAt`, and freshly fetched `main` first. A locally built tag (e.g. `llgenie/agent:test3132b`) is not a published image, and a live bot run at the pre-fix main sha cannot be a proof leg. When the job log endpoint answers `BlobNotFound`/404 while the run is in flight, say exactly "error line not yet retrievable — unlocks at run completion" and never invent a cause.

## Completion-integrity guard

When the task-relative change is a remote comment or a routed demand rather than a repo edit, a progress guard may report "no task-relevant mutation". Do not manufacture a cosmetic commit or push a duplicate branch to clear it. Record the verified pitfall in this skill as a real lane artifact, keep all evidence on-record with sha and run id, and state plainly that the implementation belongs to the other lane.
