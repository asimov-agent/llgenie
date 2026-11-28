## Why

PR #3145 merged at 2026-11-28T20:51:02Z as `b9e757144`; at 20:53:15Z the implementer lane
(`llgenie-issse-implementer`, board run 1912) pushed `ba8b795d` onto the already-merged head branch
`agent/issue-3087-verification-only`. The branch was then deleted, but the push transiently red'd
`main`'s `check-orphan-commits` (guard job 141114656824 / CI run 46188533150, `mk/gates.mk:160`,
rc=2) until re-judge 46188808448. `--force-with-lease` protects a branch TIP, not a PR's state: the
push raced the merge's branch deletion, recreated the branch, and the lane's "correctly rejected"
write-back was false. Post-hoc orphan detection cannot stop that push.

## What Changes

- Add `scripts/push_target_guard.py`: re-read the LIVE PR state for a branch immediately before
  push; refuse a branch whose newest PR is MERGED or CLOSED with a clear error naming the PR, its
  state, head sha and merge time; allow OPEN and no-PR branches; fail CLOSED on an API read error.
- Add a repository `.githooks/pre-push` hook that runs the guard for every `refs/heads/*` ref at
  push time, so a raw `git push` cannot slip past it.
- Wire `make install-push-guard` into the host lanes' pre-push surfaces (`make bot-preflight`,
  `make lane-preflight`) so the hook is installed before a lane pushes.
- Add hermetic tests that recreate the race against a local bare remote: merged head + late push is
  refused with a clear error and NO orphan reaches the remote; OPEN and no-PR controls still push.
- Update `docs/ARCHITECTURE.md` so the documented control matches the gate at the push boundary.

## Capabilities

### New Capabilities

- `push-target-guard`: a pre-push refusal for pushes onto merged/closed PR branches.

### Modified Capabilities

- None. `check-orphan-commits` keeps its post-hoc detection and baseline semantics unchanged.

## Impact

- New: `scripts/push_target_guard.py`, `.githooks/pre-push`,
  `tests/test_push_target_guard.py`, openspec change files, one agent-wiki note and one
  `docs/changes.d/` fragment.
- Edited: `mk/gates.mk`, `mk/bots.mk`, `mk/agents.mk` (target wiring),
  `docs/ARCHITECTURE.md`.
- No model policy, catalog policy, fallback order, silent-retry guard, security gate or
  orphan baseline is changed.
