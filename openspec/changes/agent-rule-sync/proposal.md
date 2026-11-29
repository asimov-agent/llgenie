# Change: sync each llgenie profile AGENTS.md and SOUL.md

## Why

No llgenie profile home carries `AGENTS.md`, so a bot standing in a stale checkout reads a stale rulebook. The souls match the tree today, and nothing checks that they stay matched without shrinking a live file.

## What Changes

- `scripts/agent_rule_sync.py` copies the repository `AGENTS.md` into each `llgenie-*` profile.
- It copies `SOUL.md` only when every non-empty live line is still in the tree file.
- The default is a dry run. Skill files are not touched.
