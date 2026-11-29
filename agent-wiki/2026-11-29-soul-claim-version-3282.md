# 2026-11-29 — claim-before-write-back versioned in the tree (#3282)

## Problem

The #3272 claim-before-write-back duty was versioned in the reviewer skill body
and in `docs/BOTS.md`, but the lane's `SOUL.md` was never changed. The standing
docs audit at `origin/main=3dbc890bd` additionally measured the skill section
and its reference as live-only: 9 SKILL.md lines and a 2242-byte
`references/verdict-writeback-claim.md` existed in the profile with no tree
counterpart, so `make sync-agent-profile PROFILE=llgenie-pr-reviever` would have
replaced 109403 bytes with 108599 and silently dropped the rule.

## What changed

- The nine-line `## Claim before the write-back (issue #3272)` section is folded
  into `agents/llgenie-pr-reviever/skills/software-development/llgenie-pr-review/SKILL.md`
  byte-identically to the live skill (`cmp` reports no difference).
- The live-only `references/verdict-writeback-claim.md` is vendored at the same
  tree path, 2242 bytes, byte-identical to its live snapshot.
- `docs/BOTS.md` names the SOUL as the rule and the skill as the procedure and
  keeps all three `scripts/bot_verdict.py` subcommands in one CLI block.
- An OpenSpec change records the duty and the handover contract.

## Handover: exact SOUL paragraph (ready to commit)

The following paragraph goes into `agents/llgenie-pr-reviever/SOUL.md` immediately
after the `## The review verdict is load-bearing state` paragraph and before
`**When you are wrong, retract in the PR, not in a DM.**`. It is verbatim what the
host guard refused to write:

```markdown
**Claim the verdict write-back on the PR, not in prose (issue #3282).** A `BOT · working on #…` line
and a kanban task are invisible to rebase-bot's `bot-claim:` coexistence check. Before a trusted-verdict
write-back, post the machine-readable `bot-claim:` marker on the PR naming the `verdict` work, its
`ttl=` deadline and the run/task id (`python3 scripts/bot_verdict.py claim`); immediately before
writing, re-measure `headRefOid` with `python3 scripts/bot_verdict.py claim-check --head <full-sha>`
and refuse a moved head with a head-correction note instead of re-pinning prose onto a commit nobody
judged; release with `bot-done:` (`python3 scripts/bot_verdict.py done`) when the verdict lands or is
abandoned. No claim, no write-back; a completed or expired claim frees the PR. The worked lifecycle is
in the `llgenie-pr-review` skill's `references/verdict-writeback-claim.md`, and `docs/BOTS.md` carries
the three commands verbatim — this paragraph is the rule the lane runs under, not a pointer alone.
```

No manifest change is needed (the profile and its `never-merge`/`never-implement`
rules are already declared), so the handover diff is this one paragraph only.

## Decisions

- The tree is the reviewed side, so the live-only lines are folded INTO the tree
  and never laundered by a reverse sync; `make sync-agent-profile` remains the
  only tree→live path and the owner runs it after merge.
- `agents/llgenie-pr-reviever/SOUL.md` is a host-protected agent-instruction
  file. A `patch` to it was refused twice (the second after a full `read_file`)
  with an approval prompt that never resolves in this headless session. Per the
  lane's own handover rule, the complete ready-to-commit file body is posted on
  the PR; no terminal/`execute_code` route is used. The paragraph is therefore
  NOT claimed as landed by this PR and issue #3282 stays open.

## Verification

- Branched from freshly fetched `origin/main=a560253b4f2e39239d7100b9424260377fb18f5e`,
  cross-checked against `gh api repos/asimov-agent/llgenie/commits/main`.
- `cmp -s` tree skill vs live skill: identical; tree reference is 2242 bytes.
- `make check-agent-profiles`, `make check-wiring`, `make check-docs` and
  `make openspec-validate NAME=soul-claim-version-3282`: rc printed at the head sha.
- No merge, no main push, no auto-merge arm, no worktree prune.

## Out of scope

Applying the SOUL paragraph itself (blocked by the host guard, verbatim body on
the PR); ticking the issue's acceptance boxes and approving the vehicle (both
belong to a different lane's review, #1644); rebase-bot's verdict-claim detector
(#3271) and the shared claim registry work value (#3270).
