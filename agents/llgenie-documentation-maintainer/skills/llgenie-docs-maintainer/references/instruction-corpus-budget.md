# The instruction-corpus budget lane (issue #6205)

`scripts/agents_budget.py` is the only reader of the corpus budget. Three families of file are
measured, one ceiling each:

| file | unit | ceiling |
|---|---|---|
| `AGENTS.md` | bytes | 20,000 |
| `agents/<profile>/SOUL.md` | lines | 40 |
| `agents/<profile>/skills/*/SKILL.md` | characters | 100,000 |

## The targets

| target | behaviour |
|---|---|
| `make agents-budget-report` | prints the census (file, measured size, ceiling, ~token estimate, grandfathered row), exits 0 whatever it finds |
| `make check-agents-budget` | exits 1 when a file crosses its ceiling with no baseline row, or measures **more** than its row in `data/agents-budget-baseline.json` |
| `make agents-budget-baseline` | re-records the grandfathered debt after a lane shrinks a file, so the ratchet's floor moves down with the corpus |

## Why the ratchet is asymmetric

The 14 files over budget when the gate landed (AGENTS.md at 110,346 bytes, SOUL files from 54 to 210
lines) are grandfathered so an open lane can green on the day it ships. From then on only shrinkage
is allowed: a lane that moves `AGENTS.md` from 110,346 to 90,000 bytes is welcome and may re-record
the baseline with `make agents-budget-baseline`; a lane that adds text to a grandfathered file is
red unless it also brings it under a ceiling.

Same shape as `make check-wiki-schema` (issue #6193) and `make check-agent-profiles-ratchet`
(issue #1090): measure, grandfather the debt, refuse growth.

## What moves the numbers down

- issue #6204: move the 568-line Loop gate section out of `AGENTS.md` into `agents/rules/loop-gate.md`.
- issues #6206–#6208: rewrite the thirteen SOUL files to the 40-line persona contract, procedure
  moving into each profile's skill.
- issue #6209: sync the split rule files into every host profile and verify byte equality in CI.
