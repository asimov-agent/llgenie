# Proposal: rebase-verdict-claim-token

## Why

The rebase bot stands down while a reviewer is writing a verdict, and it reads that claim with its
own local grammar. `scripts/rebase_bot_sweep.py:358` (`VERDICT_CLAIM_RE`) spells the run token as
`run=(?P<run>\d+)`, while the shared producer grammar `scripts/bot_claims.py:54` (`RUN_TOKEN =
"[A-Za-z0-9_.-]+"`) accepts the fleet's real token — the kanban task id the reviewer is told to
write (`run=t_8d737592`, issue #3358, and the versioned reference
`agents/llgenie-pr-reviever/skills/software-development/llgenie-pr-review/references/verdict-writeback-claim.md`).

Measured on a clean detached worktree at canonical main `99077b0ff5dfd3924ddd0b490ee10c2fde0e7914`
with the two script blobs byte-identical to main:

```
claim         = <!-- bot-claim: llgenie-pr-reviever <now-3m> verdict ttl=45m run=t_8d737592 -->
foreign_done  = <!-- bot-done: fix-bot <now-1m> repaired -->

bot_claims.CLAIM_RE parses claim                    : True
rebase.VERDICT_CLAIM_RE parses claim                : False
live_verdict_holder([claim])                        : None
live_verdict_holder([claim, foreign_done])          : None
bot_claims.occupied([claim, foreign_done], rebase)  : None
```

The same marker with `run=12345678` returns `llgenie-pr-reviever` from `live_verdict_holder`, so the
defect is the token shape, not claim reading in general. #3358 measured 12 live verdict markers, all
with a task-id token. A verdict claim the gate claims to honour is therefore invisible to the lane
that force-pushes, and after an unrelated bot's `bot-done` the PR is rebased out from under the
verdict — the collision #3270/#3271/#3272 exist to prevent. GitHub issue: #3469.

## What Changes

- `scripts/rebase_bot_sweep.py::VERDICT_CLAIM_RE` parses the `run=` token with the shared
  `bot_claims.RUN_TOKEN` grammar, so a claim written by the producer is always readable back by the
  consumer. The two grammars can no longer drift: the pattern is built from the shared constant.
- `live_verdict_holder` keeps the `run` value as an opaque string instead of `int(...)` — a kanban
  id is not a number, and `bot_claims.run_is_live` already accepts `int | str`.
- A verdict claim is still released only by the reviewer's own `bot-done`, its announced TTL, or an
  ended run — a foreign `bot-done` never releases it. That rule is unchanged and gets pinned by
  tests for both token shapes.
- `tests/test_rebase_bot_sweep.py` gains a two-shape regression table: a task-id claim and a
  decimal claim, each checked against a foreign `bot-done`, the reviewer's own `bot-done`, TTL
  expiry and an ended run, plus a sweep-level assertion that the task-id claim defers with
  `verdict_deferred` naming the holder.

## Impact

- Affected specs: none required a shared run token for the verdict consumer; this adds that
  requirement.
- Affected code: `scripts/rebase_bot_sweep.py`, `tests/test_rebase_bot_sweep.py`. The producer
  grammar in `scripts/bot_claims.py` is untouched, `make check-claim-reader` (the one-reader guard
  for the liveness read) is untouched, and no workflow trigger or gate is weakened.
- Affected GitHub state: issue #3469 body synced with this change; the rebase lane stops rebasing
  PRs whose verdict write-back is in flight.
