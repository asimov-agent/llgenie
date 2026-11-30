# Spec delta: fleet-sync-tick

## ADDED Requirements

### Requirement: a behind worktree fast-forwards unless tracked edits or an overwrite would be lost

`scripts/fleet_sync_tick.py` MUST fast-forward a checkout whose HEAD is an ancestor of the asimov-agent/llgenie `main` when the only extra paths are untracked files the incoming tree does not replace. That remote is `origin` on `$HOME/repository/git/llgenie` and `upstream` on the clone whose `origin` is a fork. The tick MUST also fast-forward `$HOME/repository/git/ai-repositories/llgenie-main` when that checkout exists. A checkout with a tracked modification MUST be left untouched. A diverged checkout MUST NOT be reset. When a fast-forward would overwrite an untracked path, the tick MUST report `held` and MUST NOT delete that path.

#### Scenario: clean and behind

- **Given** a clone that is clean and behind its `origin/main`
- **When** `refresh` runs
- **Then** the action is `ff` and the worktree matches `origin/main`

#### Scenario: untracked files do not block

- **Given** a clone that is behind `origin/main` and has an untracked file the incoming commit does not replace
- **When** `refresh` runs
- **Then** the action is `ff`, the worktree matches `origin/main`, and the untracked file is still there

#### Scenario: tracked edits are left

- **Given** a clone that is behind `origin/main` and has a tracked file modified in the worktree
- **When** `refresh` runs
- **Then** the action is `held` and the tracked edit is still there

#### Scenario: a fork named origin is not the main that is fetched

- **Given** a checkout whose `origin` fetch URL is a fork and whose `upstream` fetch URL is `asimov-agent/llgenie`, and that checkout is behind `upstream/main`
- **When** `refresh` runs
- **Then** the action is `ff` onto `upstream/main`

#### Scenario: an untracked path the incoming tree replaces is left

- **Given** a clone that is behind `origin/main` and has an untracked file at a path the incoming commit adds
- **When** `refresh` runs
- **Then** the action is `held` and that untracked file is still there

### Requirement: profile sync never forces

The tick MUST invoke `scripts/agent_profile_sync.py` without `--force`. A refusal from that script (a truncated tree, or a live file newer than the tree) MUST be printed and MUST NOT be retried with `--force`.

#### Scenario: a refusal is not forced

- **Given** a profile whose live file is newer than the tree, so `agent_profile_sync.py` exits 4
- **When** the tick syncs that profile
- **Then** the printed line is `SYNC-REFUSED` and the invocation did not pass `--force`

### Requirement: the host script is the repo file

The tick MUST copy `scripts/fleet_sync_tick.py` onto the host script paths from the refreshed clone when that file is on the clone. Until the clone has it, the tick MUST fetch the fallback branch `ci/fleet-sync-tick` from the remote resolved by `canonical_remote(clone)` — the remote whose fetch URL contains `asimov-agent/llgenie`, whatever name the clone gives it — and copy that remote's blob when the fetch succeeds. The source label MUST be `f"{remote}/{branch}"`, naming the resolved remote rather than a literal `origin`. A fork named `origin` MUST NOT supply the installed bytes. A dirty worktree edit of the script MUST NOT be the source. The clone checkout MUST stay on its current branch.

#### Scenario: main has the file

- **Given** the clone contains `scripts/fleet_sync_tick.py` and the branch blob differs
- **When** the tick installs the host copies
- **Then** those copies match the clone file byte for byte

#### Scenario: only the branch has the file and origin is canonical

- **Given** the clone's tree has no `scripts/fleet_sync_tick.py`, the clone names the canonical remote `origin`, and the branch `ci/fleet-sync-tick` on that remote has the file
- **When** the tick installs the host copies
- **Then** those copies match that branch blob, the printed source label names the resolved remote (`origin`) and the branch, and the clone stays on `main`

#### Scenario: a fork named origin cannot supply the fallback bytes

- **Given** a clone whose `origin` fetch URL is a fork and whose `upstream` fetch URL contains `asimov-agent/llgenie`, with both remotes carrying `ci/fleet-sync-tick` holding different bytes and the clone's tree holding no `scripts/fleet_sync_tick.py`
- **When** the tick installs the host copies
- **Then** the installed bytes are the canonical `upstream` branch blob and never the fork blob, and the printed source label names `upstream` and `ci/fleet-sync-tick`
