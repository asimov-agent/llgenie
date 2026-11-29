# 2026-11-29 — the rebase conflict leg can write its checkout, and its verified resolution is no longer discarded (issue #3258)

## What was verified against the issue

- The measured failure is run `46224590787` (job `141226696557`, head `e8912bb8`, base
  `6e7300d7`) at `rebased=1 failed=5 picked=6 failed_prs=#3169,#3177,#3178,#3188,#3252`. The
  job's own log says `uid=999(agent), gid=999` against `/repo`, `/repo/.git` and
  `/repo/CHANGES.md` owned `1001:1001`; `git add fails "Unable to create /repo/.git/index.lock:
  Permission denied"`, `Permission denied: /repo/.hermes-tmp.a172708edf71`, then `CHANGES.md:
  needs merge` and `[rebase-bot] rebase --continue failed`. The union resolution was computed and
  written only to the container's private scratch (`resolve_changes_md.py`) and vanished with
  `--rm`; the PR was told only "did not complete".
- `mk/bots.mk` now has `rebase-bot-agent-ownership`: `MODE=agent` resolves the image runtime
  uid/gid with `--entrypoint id` and chowns the mounted checkout to it; `MODE=host` restores the
  invoking uid/gid. `scripts/rebase_bot.sh` calls it on **both** sides of the agent leg, including
  a failed leg, so the caller can still continue/abort the rebase. No other leg's container user
  changed and no gate was weakened. Measured locally at this head with a uid-1000-owned scratch
  checkout (same non-agent owner class as the runner's 1001): `docker run --rm -v <dir>:/repo
  --entrypoint chown llgenie/agent:latest -R 999:999 /repo` → `Operation not permitted` rc=1
  because the image ends at `USER agent` (Dockerfile:320); adding `-u 0:0` to the short-lived
  chown container → rc=0 with owner `999:999`. The agent leg itself still runs as uid 999.
- The handoff is guarded: the agent may stage directly, or publish
  `.rebase-resolution/<repo-relative-path>`. The caller installs a copy only for a still-unmerged
  path, refuses conflict markers, and for `CHANGES.md` requires byte equality with
  `python3 scripts/changes_index.py render`; then it stages and continues. No artifact means a
  genuine abort, not a guessed resolution.
- A failed continue now posts the unmerged file list, the git stderr (`needs merge`) and the first
  `Permission denied` line from the redacted transcript. Both ownership legs use their own
  `hermes-ownership.*` log pair, and the conflict log is snapshotted before `MODE=host` runs, so
  the restore's own redacted output cannot erase the cause from the comment.

## Key decisions

- Ownership is granted for the conflict leg only; the image stays non-root for every other leg.
- A published copy is a full resolved file, never a diff, and is verified by the repo's own
  renderer before it can touch the index.
- Nothing in `rebase-bot.yml` / #3257's in-flight deferral tracker changed: this is a separate
  writable-path defect with its own vehicle.

## Current status

- Negative control: stashing the three source changes and running the five new tests against the
  old tree produced **5 failed**; restoring them produced **5 passed** (0 skipped). The tests
  cover artifact install, marker refusal, named EACCES, both ownership calls, and the wiring.
- Full gates and the exact CI run id are recorded in the PR's finish comment. OpenSpec change
  `rebase-conflict-writable-checkout`.
