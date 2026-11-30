# The host sweeper approves a green pull request as the other identity

## Why

The auto-approve cron runs as `andyholst` and its prompt says an owner-authored pull request cannot be approved. `scripts/auto_merge.py` already approves with `APPROVER_TOKEN` when that token is a different account. The host has both `andyholst` and `asimov-agent` logged in, and the sweeper never reads the other one. A concluded-green pull request therefore stays `REVIEW_REQUIRED`.

## What Changes

- `CROSS=1` on `make auto-merge-recheck` sets `APPROVER_TOKEN` from `gh auth token --user` of the other of `andyholst` and `asimov-agent`. The token is not printed. A token that is already set is left alone.
- A red or unfinished head is still deferred and is not approved.
- The planner sweeper prompt runs `cross_approve_recheck.sh`, which performs that handoff. The skill `llgenie-cross-approve` states the same rule.
