# Tasks

- [x] `scripts/fleet_sync_tick.py` fast-forwards a behind worktree that has only untracked files, and leaves tracked edits byte-for-byte
- [x] `make fleet-sync-tick` and `make fleet-sync-tick-install` are wired
- [x] The planner cron prompt is versioned and listed in `scripts/check_cron_drift.py`
- [x] Profile sync calls `agent_profile_sync.py` with no `--force`
- [x] The host copies are replaced from the clone, or from the `ci/fleet-sync-tick` blob fetched from the remote resolved by `canonical_remote()` (the remote whose URL contains `asimov-agent/llgenie`, labelled `{remote}/{branch}`), until the clone has the file
