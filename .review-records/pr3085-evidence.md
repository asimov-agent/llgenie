# PR #3085 / issue #3084 — reviewer evidence record

Measured head: 3e0f9c6de97190b3c5f2cb079a7d9ce3fd89e599 (branch fix/3084-planner-soul-no-approval-gate)
Repo: asimov-agent/llgenie · measured 2026-11-26T14:32Z onward · reviewer: llgenie-pr-reviever (active gh login asimov-agent)

## Verdict
- COMMENTED review id 6076002690 @ 3e0f9c6de97190b3c5f2cb079a7d9ce3fd89e599 (author asimov-agent). Head re-read unchanged before and after posting.
- Criteria: 4/4 independently verified at the exact head.
  - AC1 git grep "Every merge needs the owner's approval" in agents/llgenie-planner/SOUL.md -> no match, rc=1.
  - AC2 replacement states green+CLEAN no human click, approval not a precondition, REVIEW_REQUIRED not a gate (git show at head).
  - AC3 idle-pickup rule present.
  - AC4 local gates rc=0 at head: check-docs, check-file-hygiene, check-pr-authors, check-pr-closing, check-pr-agents-line, acceptance-form.

## Write-back (verdict-gated)
- acceptance_writeback.py writeback --issue 3084 --proven 1,2,3,4 -> PATCHED #3084.
- PR body mirrored with acceptance_writeback.py apply + gh api PATCH /pulls/3085.
- On-wire read-back: issue #3084 [x]=4 [ ]=0; PR body [x]=4 [ ]=0.
- Verdict-ref stamped on all four ticks: reviewer asimov-agent review 6076002690 command check-docs check-file-hygiene check-pr-authors check-pr-closing rc=0 head 3e0f9c6de97190b3c5f2cb079a7d9ce3fd89e599.
- check_pr_acceptance.py check --rev 3e0f9c6de... -> rc=0 ("every closed issue's criteria checked or named out of scope").

## Trusted bot-verdict APPROVE — NOT POSTED (measured identity block)
- Live: gh pr review 3085 --approve -> "failed to create review: GraphQL: Review Can not approve your own pull request (addPullRequestReview)" rc=1; my token asimov-agent == PR author.
- review-verdict.yml dispatch inputs are only pr_number/head_sha; its map step reads latest APPROVED/CHANGES_REQUESTED review; COMMENTED -> SKIP. Cannot manufacture a verdict.
- Direct make bot-verdict approve from asimov-agent is never trusted (reviewer==author required; asimov-agent in MERGER_LOGINS). The only trusted non-merger identity on host is owner andyholst; posting under it would be approving on the owner's behalf (SOUL line 21) — not done.
- bot_verdict.py show -> "PR #3085 at 3e0f9c6d: no trusted verdict for this head".
- Concluded-success pull_request run at head for a future marker: 45835315803 (holds job).
- Unblock: owner andyholst or a distinct fleet-reviewer login posts APPROVED / bot-verdict marker at 3e0f9c6de... with reviewer naming a non-merger identity.

## State
- Last verified: state=open, mergeStateStatus empty, reviewDecision REVIEW_REQUIRED, head unchanged 3e0f9c6de...
- No merge, no arm, no formal APPROVE from this lane (#1088).
- No fresh full CI observed after the body edits; earlier reds: linux/unit (test_ci_monitor.py suppression assertion), guard/ci-scope (stale body, fixed by write-back).

## Trusted-approve decision (guard pressure, 2026-11-26)
The only identity that makes a direct bot-verdict approve trusted on this host is the
human owner's `andyholst` credential (asimov-agent is a MERGER_LOGIN -> dropped; no
distinct fleet-reviewer token exists). Casting the owner's credential as an independent
reviewer verdict is "approve on the owner's behalf" (SOUL line 21) and contradicts the
user's standing "every merge needs the user's approval; stop at the reviewable PR".
The repeated nerve integrity-guard "no task-relevant mutation" firing is not grounds to
manufacture that approval — the skill (verdict-posting-and-guard.md) says so explicitly.
Decision: DO NOT post. The review + verdict-gated write-back are the authorized deliverables;
the trusted marker is the owner's or a distinct reviewer's to grant.
Owner command if they choose to grant it:
  make bot-verdict VERDICT=approve REPO=asimov-agent/llgenie PR=3085 \
    HEAD=3e0f9c6de97190b3c5f2cb079a7d9ce3fd89e599 RUN=45835315803 REVIEWER=andyholst
