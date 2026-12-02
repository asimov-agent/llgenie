# Spec delta: fleet-sync-runner

## ADDED Requirements

### Requirement: the runner syncs like the host tick and leaves the host script alone

`scripts/fleet_sync_tick.py --runner` MUST fast-forward a clean fleet clone that is behind `origin/main` and MUST leave a dirty fleet clone untouched. It MUST NOT write the host cron script paths.

#### Scenario: clean then dirty

- **Given** a runner fleet clone that is clean and behind `origin/main`, and then the same clone with an untracked file while `origin/main` moves again
- **When** `runner` runs each time
- **Then** the first run fast-forwards and the second reports `WORKTREE-HELD`, and the host script bytes are unchanged

### Requirement: profile sync never forces

The runner MUST call `scripts/agent_profile_sync.py` without `--force`.

#### Scenario: the runner does not pass force

- **Given** the runner entry point
- **When** it syncs profiles
- **Then** the invocation does not include `--force`
