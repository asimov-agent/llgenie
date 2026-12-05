## Why

Issue #244: the repo has exactly one notion of "context" for engine launches — `{context}` / `{context_flag}` in `scripts/engine_skills.py`, hardcoded to `65536` unless `LLGENIE_CONTEXT` is set — and only TensorFold's Metal launch uses it. Meanwhile the llama.cpp path derives its window from the model's trained ceiling and the card's KV budget (`serve_plan`, issue #247), and Strata launches with no context at all (issue #245). Three different "right answers" for one host, with no stated rule: the agent floor (65,536), the model's trained window (262,144 for Qwen3.8-Flash-Next), and the KV budget the card can actually hold. Nothing says which wins, per engine, or where the number came from — so `--dry` shows a bare command line and a reviewer cannot see the decision.

## What Changes

- `scripts/context_policy.py` becomes the single home of the policy: **operator override → trained ceiling → KV/RAM budget → agent floor**, resolved per engine and backend, returning the window plus the reason it was chosen.
- Every engine skill declares `context_policy:` in its front matter (`budget`, `floor`, or `engine-decides`), so an engine that does not request a window states why instead of silently inheriting the 64K default.
- `scripts/engine_skills.py` renders `{context}` / `{context_flag}` from that decision instead of a literal, and carries `{context_reason}` so the reason travels with the plan.
- `llgenie --pick ... --engine <id> --dry` prints the chosen context and its source for every engine, so the decision is reviewable without starting a server (issue #244 AC3).
- `make check-context-policy` (and `make context-policy-report`) fail when a skill declares no policy or declares `budget` while emitting no context flag.

## Out of scope

- Deriving Strata's KV/tier parameters from the hardware is issue #245; this change only gives Strata a declared policy and the ceiling from the model map that issue #243 (PR #5907) landed.
