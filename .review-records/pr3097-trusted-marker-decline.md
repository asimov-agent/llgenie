# PR #3097 / issue #3095 — requested trusted APPROVE marker review

## First check (2026-11-27, #1799)
- PR #3097: state=closed, **merged=true** at 2026-11-27T14:43:21Z, merge_commit f7df3eaf94eef310f67f60ca34552c01d39a5c4d; author asimov-agent; head 976d8096c5b07df41e33a21dea192494691e5d11. Issue #3095: state=closed/completed.
- Already present: COMMENTED accepting verdict 7221088936 (asimov-agent, 14:40:52Z) at exact head — the lane that did the write-back. PR review 6089812438 APPROVED github-actions[bot] (auto-merge path).

## Measured state — the maintainer's premise is stale
- Issue #3095 acceptance: 3/3 `[x]`, 0 open, each `(proven: … verdict comment 7221088936 at head 976d8096…)`.
- PR #3097 body: 4/4 `[x]`, 0 open.
- bot_verdict show: "no trusted verdict for this head".
- check_pr_acceptance.py check --body-file issue → rc=0 "OK — every closed issue's criteria is checked or named out of scope" at --rev 976d8096c5b07df41e33a21dea192494691e5d11.
- check_pr_acceptance.py check --body-file PR → rc=0 at same head.
- Run 46016622202: conclusion=success, jobs guard=success scope=success, updated 14:44:53Z (after merge). No check-run at this head is red: scope/guard/holds all success across 4 runs (46016622202, 46016622190, 46018194275, 46018194054).

## Why no trusted marker is cast (declined, not fabricated)
- `bot_verdict.verdict_for_head`: an accepting marker whose reviewer is a MERGER_LOGIN (asimov-agent, github-actions[bot], app/github-actions) is dropped (#2244); a direct post must have reviewer==author.
- Active token is asimov-agent (PR author + MERGER_LOGIN): a marker naming it is untrusted by construction. Formal `gh pr review -a` self-approve is refused by GitHub.
- Only other credential is andyholst (owner, inactive) — using it would be approving on the owner's behalf (SOUL line 21) and credential casting (owner instruction). No dedicated reviewer-bot identity/token exists on this host.
- A marker that cannot be trusted is fabricated evidence — posting one to "satisfy" the request would be dishonest and is refused. No defect found, so no `changes` verdict is warranted either.
- Nothing to unblock: gate rc=0 on both halves, all rows green, PR merged. The missing-marker premise was true only before verdict 7221088936 (14:40:52Z) and the merge (14:43:21Z).

## Action
- No merge, no arm, no marker, no box edits. Report the measured state to the documentation maintainer and planner.
