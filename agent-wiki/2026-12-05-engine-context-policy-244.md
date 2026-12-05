# Engine context policy (issue #244)

**Verified against:** `openspec/changes/context-policy/specs/engine-context-policy/spec.md`

## What was verified

- `scripts/context_policy.py` is the one home of the rule: `LLGENIE_CONTEXT` override →
  the model's trained `context_length` ceiling → the KV/RAM budget
  (`KV_MEMORY_SHARE` of the card at `KV_BYTES_PER_TOKEN_DEFAULT`) → the 65,536 agent floor.
  `decide()` returns the window plus its source and reason; `engine_skills.context()` now
  renders `{context}` / `{context_flag}` from it instead of a literal `65536`.
- Every one of the 18 engine skills declares `context_policy`: `derived` (TensorFold Metal),
  `pinned` (exllama's `-cs 32768`), `serve-path` (the three llama.cpp families, windowed by
  the #247 serve derivation), and `engine-decides` (the other 13, each with the reason in
  the declaration comment).
- `llgenie --pick … --engine <id> --dry` prints `Context: …` for an engine launch, so the
  decision is reviewable without starting a server (AC3). The llama.cpp path already printed
  its derived window.
- `make check-context-policy` is the gate: a skill with no declaration, a `derived`/`pinned`
  skill whose launch carries no flag, or an `engine-decides`/`serve-path` skill that does, is
  a finding. It is wired into `make ci-unit` after `make check-engine-skill-gap` and
  classified DEFERRED in `scripts/issue_bot_gates.py`.
- `tests/test_context_policy.py` (13 tests) pins the resolution order, the floor never being
  undershot, the contradiction rules, and the parity of the real skills; one test removes a
  real skill's declaration to prove the gate is not vacuous.

## Key decisions

- "Asks for nothing" is a decision, not a gap: `engine-decides` and `serve-path` render an
  empty flag, and the reason travels with the plan as `context_reason`.
- The gate module (`scripts/check_context_policy.py`) reads the skills through the ONE
  front-matter loader (`engine_skills.load_skill`) rather than parsing them again, and the
  policy module imports nothing from it — the #795 layering gate refuses a cycle, so the
  CLI and the policy are separate modules.
- `context_policy` sits in the Product path group and `check_context_policy` in Structural
  gates with its stated cross-border edge.

## Status

OpenSpec change `context-policy` validated; the gate, the docs, the README row and the
`CHANGES.md` fragment ship in the same commit as the code. Strata's hardware-derived KV
window remains issue #245.
