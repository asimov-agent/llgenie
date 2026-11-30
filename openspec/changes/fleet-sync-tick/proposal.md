# Change: a host tick that keeps the fleet worktree and the llgenie profiles current

## Why

The planner cron measures `~/repository/git/llgenie` and the live profiles, then leaves both where they are. The checkout falls behind `origin/main` and stays dirty, and a live profile drifts from `agents/<profile>/` because step 12 of the orchestrator tick is measure-only. Nothing on a clock fast-forwards a clean worktree or runs `agent_profile_sync.py`.

## What Changes

- `scripts/fleet_sync_tick.py` fast-forwards the clean monitor clone, fast-forwards the fleet worktree when it is behind and has no tracked edits, and syncs each `llgenie-*` profile from the clone with no `--force`. Untracked files do not block that fast-forward.
- `make fleet-sync-tick` runs it. `make fleet-sync-tick-install` copies the file byte-identically onto the host script paths the cron executes.
- The planner prompt `agents/llgenie-planner/prompts/llgenie-fleet-sync-tick.md` is the versioned text of the cron job, checked by `scripts/check_cron_drift.py`.
