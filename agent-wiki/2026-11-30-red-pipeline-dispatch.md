# A concluded red pipeline is that pull request's work (#3395)

The 2026-11-30 00:14 tick read `check-pr-acceptance-body` on 30 of 31 open pull requests and collapsed them into one shared defect. Two existing issues were dispatched. The other red heads were left without a lane on that branch.

The tick prompt and `references/orchestrator-tick-contract.md` now say a concluded failure is per pull request. `QUEUED` or `IN_PROGRESS` is not a failure. Acceptance, acceptance-body, and commit-checkbox failures are dispatched to the owning lane, up to 10 cards on that lane. Collapse to one tracker only when the log shows one shared gate, the measured case being ci-verdict with no scope decision. The planner does not tick a box and does not push main.

This branch is cut from current `origin/main`. It does not carry the rebase-push commits. The live host prompt is the rebased #3389 prompt plus this rule, so the tick keeps both.
