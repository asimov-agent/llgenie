# Proposal: battery-concurrency-policy

## Why

Both live batteries — `registry-liveness.yml` and `ci-hf-live.yml` — run every push to `main` inside ONE shared concurrency group with `cancel-in-progress: false`. GitHub cancels a run that is queued in a group when a newer run in that group is created, so a burst of merges leaves landing heads with no battery run of their own. Measured 2026-12-04 on `origin/main` `cd7ab9dff22dd4107e5f72296a3c0f279374158e`: registry-liveness run `47310773975` (created 09:53:38Z) was cancelled at 09:57:46Z, one second after push run `47311398526` was created; ci-hf-live schedule run `47310434586` was cancelled at 09:53:40Z, one second after push run `47310773995` was created.

`make post-merge-live-check` then reads "the newest completed main run" — a run that measured a different tree, or nothing at all. A landing whose head never ran a battery is an unverified landing (issue #2900), and the checker had no way to tell "the battery is green" from "the battery never measured this landing".

Issue #5887 is the deferred half of #5886: the checker must stop treating a dropped run as evidence, and the policy must be decided and written down.

## What changes

1. **Each head gets its own group.** A battery's concurrency group is keyed to the head it measures (`github.sha` for a push to main) or to the run itself (`github.run_id` for a scheduled probe), so a landing run is never dropped from the queue.
2. **The policy is written next to the block** and enforced by `scripts/check_workflows.py`: a battery workflow's `concurrency.group` must carry that key and `cancel-in-progress` must stay `false` (issue #275 — a bot never cancels an in-progress run).
3. **The landing record names the head it read.** `scripts/post_merge_live_check.py` reports the run's `head_sha` and refuses to certify a landing whose newest battery run measured a head other than the current `main` tip.

## Not covered

- `engine-build.yml`'s own concurrency group (its queue storm is the monitor half, filed as https://github.com/asimov-agent/llgenie/issues/5889). The engine-build group and its `cancel-in-progress: false` stay exactly as they are.
