# Proposal: red-head-dispatch

## Why

A tick that sees the same make target on many pull requests collapses them into one tracker. Measured 2026-11-30: the 03:05 pass called the acceptance reds one shared gate and dispatched none of them. Two heads that both failed `make check-pr-acceptance-body` had different unticked item text. The rebase sweep the same morning reported already-clean for every open head and stopped, so a current red head got no fix card.

## What Changes

- `agents/llgenie-planner/bin/red_head_dispatch.py` prints one row per open pull request for `check-pr-acceptance`, `check-pr-acceptance-body`, `check-pr-commit-checkboxes`, and `check-pr-closing`. The longest check name matches first. Dry-run is the default. `--apply` creates one scratch card per row and dispatches once.
- A card whose title names only merged `PR #N` numbers is completed with the merge sha. A title that also names an open pull request stays.
- The orchestrator tick prompt and the rebase prompt both name `red_head_dispatch.py --apply`. Already-clean is not done while one of those four checks is red.
- The planner skill states that those four checks are not the shared-cause case. A shared assertion on the default branch stays one card on its existing vehicle.

## Impact

- Affected code: the planner bin script, its unit test, the tick prompt, the rebase prompt, and the planner skill.
- The host copy of the script is installed beside the prompt that calls it. The sweeper checkout is not edited.
