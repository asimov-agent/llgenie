# Proposal: pin the instruction-corpus budget

## Why

`AGENTS.md` on `origin/main` `bc80ab9d8` measures **110,346 bytes / 1,611 lines**. The thirteen
`agents/*/SOUL.md` files run 54–210 lines, and the largest profile `SKILL.md` is 99,956 characters.
Nothing in the tree measures any of it: `make check-agent-profiles-ratchet` ratchets findings inside
the profiles, but the root instruction file has no ceiling, so the corpus can only grow. Issue
https://github.com/asimov-agent/llgenie/issues/6203 asks for a 20 KB root; a split cannot be
scheduled until the size is a number a gate prints.

## What Changes

- `scripts/agents_budget.py` measures every instruction file the budget covers: `AGENTS.md` (bytes),
  each `agents/<profile>/SOUL.md` (lines), each `agents/<profile>/skills/*/SKILL.md` (characters).
- Ceilings: `AGENTS_MAX_BYTES = 20_000`, `SOUL_MAX_LINES = 40`, `SKILL_MAX_CHARS = 100_000` — the
  skill ceiling is the cap `scripts/check_agent_profiles.py` already enforces, restated here so one
  file owns the number.
- `data/agents-budget-baseline.json` grandfatheres the 14 files that are already over budget at
  landing. A grandfathered file may only shrink: growth past its recorded row is RED, and a file
  that crosses its ceiling for the first time with no baseline row is RED.
- `make agents-budget-report` prints the census and exits 0; `make check-agents-budget` fails on a
  finding and runs in the `ci-unit` battery, classified in `scripts/issue_bot_gates.py::DEFERRED`
  and placed in the `Structural gates` package layer.

## Impact

The corpus stops being an unmeasured blob: every later lane that splits `AGENTS.md` or rewrites a
SOUL has a target number, a proof it moved, and a gate that refuses to let it move back.
