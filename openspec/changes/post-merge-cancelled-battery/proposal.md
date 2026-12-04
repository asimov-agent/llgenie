# post-merge-cancelled-battery — proposal

Issue: [#5886](https://github.com/asimov-agent/llgenie/issues/5886)

## Why

`make post-merge-live-check` (`scripts/post_merge_live_check.py`, issue #2900) is the landing record: it
reads the newest *completed* `main` run of each live battery (`registry-liveness.yml`, `ci-hf-live.yml`)
and exits non-zero when a battery is not `success`. Measured 2026-12-04T10:22:22Z on `origin/main`
`cd7ab9dff22dd4107e5f72296a3c0f279374158e`: registry-liveness run 47310773975 (push, created
2026-12-04T09:53:38Z, from the merge of #5878) concluded `cancelled` while its only job `ci-verdict` is
`completed success`; ci-hf-live run 47310773995 (same merge) is `cancelled`; the scheduled ci-hf-live run
47310434586 is `cancelled` too. The cause is measured, not inferred: a run queued in a concurrency group
(`registry-liveness.yml:56-58`, `ci-hf-live.yml:44-46`, both `cancel-in-progress: false`) is dropped the
second the next run in that group is created — 47310773975 was cancelled at 09:57:46Z, one second after
47311398526 was created at 09:57:45Z; 47310434586 was cancelled at 09:53:40Z, one second after 47310773995
was created. The checker collapses "in flight", "dropped while queued" and "failed" into the same
`green=0`, so a landing whose battery was merely superseded reads as a red battery.

## What Changes

- `scripts/post_merge_live_check.py`: each battery verdict is one of three states — `green` (conclusion
  `success`), `red` (conclusion `failure`/`timed_out`/`startup_failure`), or `pending` (status
  `in_progress`/`queued`) — and a `cancelled` run is resolved by reading its own jobs: any job with a
  `failure` conclusion is `red`; a cancelled run with no failed job is a **supersession** (GitHub dropped a
  queued run), so the verdict walks to the newest main run that is not itself superseded and records the
  dropped run ids in the output. If nothing but superseded runs exists, the battery is `red`
  ("never ran").
- `scripts/post_merge_live_check.py` exits `0` when every battery is green and the fingerprint matches,
  `1` when a battery is red, `3` when a battery is still in flight (the landing is not yet certifiable, and
  the in-flight run id is named), and `2` when the stream cannot be read — a pending landing is never
  reported as a red battery.
- `mk/engines.mk:178`: the target's comment documents the three-state verdict and the exit codes.
- `tests/test_post_merge_live_check.py`: pins the classification with a fake run reader (in-flight is not
  red; a superseded run with a green successor is green and names the successor; a cancelled run whose own
  job failed is red; a cancelled run with no successor is red), and the negative control that the old
  newest-completed read reddens the same fixture the new read clears.

Not covered (its own issue, #5887): whether the batteries should run per-head instead of in one shared
concurrency group — https://github.com/asimov-agent/llgenie/issues/5887

## Benefit

A landing is recorded against the run that actually ran. A red `post-merge-live-check` means a real
failure, an in-flight battery says "wait", and the output names the runs it dropped so the concurrency
behaviour is visible instead of inferred.
