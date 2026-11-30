# check-cron-drift documents two jobs while the gate checks three (issue #3453)

At `origin/main@483b38d2974260c468e62e03ccc976a8a454bf3f` (fresh fetch, dispatch sha, distance 0),
`scripts/check_cron_drift.py:36-40` carries three `CRON_JOBS` rows and a live `make -s check-cron-drift`
prints `3 job(s) checked`, but both user-facing descriptions named only the first two:

- `docs/BOTS.md:685` and the `##` help line at `mk/agents.mk:44` listed
  `db0a3e1a3d7c` (auto-approve-merge) and `71c5192ebdba` (auto-rebase-resolve) and cited only #2359.
- The third row, `79ab6036c411` / **llgenie-fleet-sync-tick**, landed with #3363 (and its doc surface
  was named in #3361). It was not named in either description, so a reader could conclude the
  write-capable fleet-sync cron was not drift-gated at all.

## What changed

Both lines now name all three job ids and state the rule that makes the wording self-maintaining:
`CRON_JOBS` is the roster — every row is checked, and the ids are examples of the current three, not a
hand-kept allowlist. Citations are #2359 (gate created), #3361 and #3363 (third job added), alongside
#3453 (this doc fix). The gate's code, its tests and the live prompt files are untouched.

## Measurement (real live bytes, read-only)

`make -s check-cron-drift` at the base, from the branch worktree:

```
[check-cron-drift] OK db0a3e1a3d7c: live prompt == versioned (1996 b)
[check-cron-drift] DRIFT 71c5192ebdba: LIVE prompt (4108 b) != versioned copy llgenie-auto-rebase-resolve.md (3487 b)
[check-cron-drift] OK 79ab6036c411: live prompt == versioned (1423 b)
[check-cron-drift] 3 job(s) checked -- drift, apply the versioned prompts
```

Exit 2 here is **solely** the unrelated live prompt drift on `71c5192ebdba` — that is a planner sync
item (#3452's sibling), not this finding, and it must not be "fixed" by weakening or changing the
gate. The roster evidence this issue needs is the three checked ids, which now match both docs.

`make -s check-docs` at the base: rc 0, 401 user-facing targets documented, 1077 notes each indexed.

## References

- #3453 — the doc gap fixed here; #2359 — the gate and its original two rows.
- #3361 / #3363 — the fleet-sync-tick cron and the `CRON_JOBS` row that made the roster three.
- The change-note trio (this note, its `docs/changes.d/` row and the rendered `CHANGES.md` index row)
  ships with the doc edit so `check-docs` stays green.
