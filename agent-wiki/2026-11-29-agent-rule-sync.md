# 2026-11-29 — agent rule sync (issue #3377)

## What was verified

- `scripts/agent_rule_sync.py` plans `AGENTS-MISSING` when a profile has no `AGENTS.md`, and `apply` writes the repository file. Covered by `tests/test_agent_rule_sync.py`.
- A live `SOUL.md` line that the tree lacks is `SOUL-REFUSED` and is not overwritten. A live soul that is only behind the tree is written.

## Decision

`make agent-rule-sync` is a dry run. `APPLY=1` writes `AGENTS.md` and a non-shrinking `SOUL.md`. Skill files stay untouched, and the sync does not pass `--force`.
