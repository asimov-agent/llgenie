# Spec delta: fleet-sync-tick

## ADDED Requirements

### Requirement: a clean behind worktree fast-forwards and a dirty one is left

`scripts/fleet_sync_tick.py` MUST fast-forward a checkout whose worktree is clean and whose HEAD is an ancestor of `origin/main`. A checkout with any uncommitted or untracked path MUST be left untouched, including files that a fast-forward would have replaced. A diverged checkout MUST NOT be reset.

#### Scenario: clean and behind

- **Given** a clone that is clean and behind its `origin/main`
- **When** `refresh` runs
- **Then** the action is `ff` and the worktree matches `origin/main`

#### Scenario: dirty and behind

- **Given** a clone that is behind `origin/main` and has an untracked file
- **When** `refresh` runs
- **Then** the action is `held` and the untracked file and the old tree are still there

### Requirement: profile sync never forces

The tick MUST invoke `scripts/agent_profile_sync.py` without `--force`. A refusal from that script (a truncated tree, or a live file newer than the tree) MUST be printed and MUST NOT be retried with `--force`.

#### Scenario: a refusal is not forced

- **Given** a profile whose live file is newer than the tree, so `agent_profile_sync.py` exits 4
- **When** the tick syncs that profile
- **Then** the printed line is `SYNC-REFUSED` and the invocation did not pass `--force`

### Requirement: the host script is the repo file

The tick MUST copy `scripts/fleet_sync_tick.py` onto the host script paths from the refreshed clone when that file is on the clone. Until the clone has it, the tick MUST copy the blob `origin/ci/fleet-sync-tick:scripts/fleet_sync_tick.py` when that fetch succeeds. A dirty worktree edit of the script MUST NOT be the source. The clone checkout MUST stay on its current branch.

#### Scenario: main has the file

- **Given** the clone contains `scripts/fleet_sync_tick.py` and the branch blob differs
- **When** the tick installs the host copies
- **Then** those copies match the clone file byte for byte

#### Scenario: only the branch has the file

- **Given** the clone's tree has no `scripts/fleet_sync_tick.py` and `origin/ci/fleet-sync-tick` has one
- **When** the tick installs the host copies
- **Then** those copies match that branch blob and the clone stays on `main`
