# Paired-head outcome guard cannot be overridden by a bare wire (#3124 follow-up)

Branch `agent/issue-3124-ac2-wire`, cut from freshly fetched `origin/main@65766cbf17ad90adfdc626cb703530e7a2cf579f` (AGENTS stamp `65766cbf… 109563b 1602l`).

## What changed

- `scripts/check_bot_outcome.py verify-changed-path` no longer treats `BOT_OUTCOME_CHANGED=true` as head movement when a run supplies both `PRE_HEAD` and `POST_HEAD`. A paired-head repair is judged by the measured heads (or an issue branch created by that run); the bare wire cannot rubber-stamp a `pre == post` no-op and let a bot write `bot-done … fixed`.
- Where no head pair exists (registry-sync, issue-bot, engine-bump, rebase-bot), the measured `BOT_OUTCOME_CHANGED` wire is still honoured — no signal was weakened.
- Regression tests cover both shapes: the wire-vs-noop case exits non-zero, and the wire-without-heads case still passes.

## Verification

Decisive probe at head `4f1daa358eca9a8b215d77233302fbb6ae41486e`:

```
BOT_OUTCOME_CHANGED=true python3 scripts/check_bot_outcome.py verify-changed-path --no-gh --pre-head abc --post-head abc
rc=2  [check-bot-outcome] NO CHANGED PATH — post-head equals pre-head … NO `bot-done … fixed` marker
```

The same probe returned rc=0 / `OK … (head_moved)` at the merged PR #3126 head `c5d93a8e`. Helper tests 13 passed; focused suite 103 passed; `check-workflows`, `check-docs`, `check-proc-gate`, `openspec-validate` rc=0 locally.

## Not covered

- No merge, no arm, no self-tick by this lane; PR #3139 is ready for review only.
