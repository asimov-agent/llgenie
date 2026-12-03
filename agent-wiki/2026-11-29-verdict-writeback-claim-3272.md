# 2026-11-29 — verdict write-back publishes a machine-readable claim (#3272)

## Problem

The reviewer announced an in-flight write-back only in prose and in a kanban task.
Rebase-bot's coexistence check reads `bot-claim:` markers (`scripts/rebase_bot_sweep.py:417`)
and its in-flight check reads CI check-runs (`_checks()` `:243-261`), so a verdict could
be written against a head that had already been rebased. AUDIT-1245 measured two head
corrections on PR #3262. `claim_comment()`'s work set was `refine|implement|fix|rebase|clean` —
no `verdict` value — and the reviewer posted no claim at all.

## What changed

`scripts/bot_verdict.py` gains `claim`, `done` and `claim-check`. One shared marker
shape (`<!-- bot-claim: <bot> <ts> verdict ttl=<n>m run=<id> -->`) is written by
`claim` and read by `claim-check`; `done` writes the `bot-done:` release. The gate
re-measures `headRefOid` and refuses a write-back when the head moved, when no live
claim from the reviewer holds, when a later `bot-done:` released it, or when the
`ttl=` window elapsed. The `run=` slot accepts a task id (`t_85e4f6f2`) as well as a
numeric run id. No acceptance tick was weakened; only a refusal path was added.

## Decisions

- The marker shape is the one `bot_claims.py` reads plus the `verdict` work value
  that sibling issue #3270 adds to its registry. This module does not edit that file.
- `claim_reader_guard.py` fences the run-liveness probe; this module never opens it.
- The consumer half (rebase-bot reading the verdict claim) is sibling issue #3271.

## Verification

- `tests/test_bot_verdict.py`: 30 passed with the repo venv python
  (`pytest --noconftest tests/test_bot_verdict.py -q`), including nine new cases:
  round trip, no claim, live claim, `bot-done:`, expired, moved head, another bot,
  CLI claim/done, CLI claim-check refusal.
- Measured at `origin/main@24d4effaf8d25772a6799e511947d15724c2fa18`.

## Out of scope

No rebase, push, merge or tick of #3262 or any other PR; no edit to `bot_claims.py`
or `rebase_bot_sweep.py`; no auto-merge armed before the final push.
