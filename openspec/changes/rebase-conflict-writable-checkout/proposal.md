# Proposal: rebase-conflict-writable-checkout

## Why

Issue #3258 (AUDIT-1245, run `46224590787`, job `141226696557`, head `e8912bb8`). The
rebase-bot conflict leg ran in the agent image as `uid=999(agent)` against a runner checkout
owned `1001:1001`. Its own log names the cause five times: `git add fails "Unable to create
/repo/.git/index.lock: Permission denied"`, `Permission denied: /repo/.hermes-tmp.*`, then
`CHANGES.md: needs merge`, `[rebase-bot] rebase --continue failed`. The drain ended
`rebased=1 failed=5 picked=6 failed_prs=#3169,#3177,#3178,#3188,#3252` even though every leg
had computed a verified union resolution; the artifacts were left in the container's private
scratch and discarded with `--rm`. The PR comment said only "did not complete".

## What Changes

- `make rebase-bot-agent-ownership` grants the agent image's runtime uid/gid write access to the
  mounted checkout before the conflict leg and restores the invoking user's ownership after it,
  including when the leg fails. Other agent legs keep the image's non-root default.
- `scripts/rebase_bot.sh` asks the agent to stage directly and, as a deterministic fallback,
  publish resolved copies under `.rebase-resolution/<repo-relative-path>`. After the leg, the
  caller installs only artifacts that mirror a still-unmerged path, checks conflict markers and
  renderer equality for `CHANGES.md`, stages them and only then continues the rebase.
- A failed `rebase --continue` reports the unmerged paths, its own stderr and the first
  `Permission denied` line of the redacted agent transcript, not a bare "did not complete".
- The preloaded `rebase-conflict` skill documents the handoff contract. Tests cover a uid-999
  leg against a 1001-owned checkout with a published artifact, a genuine no-artifact abort and
  a marker-bearing artifact rejection.

## Impact

- Affected specs: `rebase-conflict-writeback` (ADDED: writable checkout, verified handoff,
  named failure).
- Affected code: `mk/bots.mk`, `scripts/rebase_bot.sh`, `.hermes/skills/rebase-conflict/SKILL.md`,
  `tests/test_rebase_bot_sweep.py`, `docs/BOTS.md`, dated docs note/index.
- Out of scope: #3257's in-flight deferral tracker (its own vehicle, PR #3262), rebasing any
  branch, re-adding a schedule to `rebase-bot.yml`, and weakening any gate to make a red green.
