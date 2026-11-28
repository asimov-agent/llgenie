# Bot outcome changed-path backstop (issue #3124)

Branch `agent/issue-3124-bot-outcome-backstop`, cut from freshly fetched `origin/main@d5858e8615cb780858bef441cb48d4ae46ab9436`.

## What changed

- `scripts/check_bot_outcome.py verify-changed-path` exits non-zero when there is no durable changed artifact: the post-head equals the pre-head, no `agent/issue-<n>-*` branch on origin matches the issue, and no PR names it. An unrelated issue branch is not evidence. When a run supplies BOTH heads (a repair of an existing vehicle), a pre-existing branch or PR cannot prove change — only a moved head, a measured diff or an issue branch created by that run counts.
- An empty PR/issue body and a session that was never created are vacuous and count as no changed path, even when a head moved.
- `make verify-bot-outcome` is the shared seam; every bot outcome step that can write a `bot-done … fixed` marker passes through the guard (subset assertion in tests, so a new bot inherits it). The guard feeds the helper a **measured** signal — diff output, pre/post head, rebase count or routed PR/issue — never a hard-coded `true`. `security-bot` measures the head around the step that opens its PR; every other bot runs the guard before the marker. The helper only adds a failure mode; no existing gate was weakened.
- Root causes #3121, #3123 and #3120 stay with their owners; this is the shared backstop they will call.

## Verification

`pytest tests/test_check_bot_outcome.py -q` (11 passed), `make check-workflows`, `make openspec-validate NAME=bot-outcome-changed-path-3124`, `make -s check-docs`. The paired-head rule was found by a live fix-bot dispatch that ended green with PRE == POST while an old PR named the issue; the helper now refuses that no-op instead of writing `bot-done … fixed`. Live proof at head `2385a5de`: dispatch `46154276238` (job `141007358794`) ended `failure` on `[check-bot-outcome] NO CHANGED PATH — post-head equals pre-head`, and PR comment `7240641186` ended `bot-done … gave-up`, never `fixed`. CI run `46154271036`, unit job `141007458310`, ended success with `4581 passed, 13638 deselected in 1440.34s` at that head.

## Not covered

- Per-bot triage/skill wiring (#3121), fix-bot live-body fetch (#3123), planner audit counts (#3120).
- No merge, no arm, no self-tick (#1088/#1644).
