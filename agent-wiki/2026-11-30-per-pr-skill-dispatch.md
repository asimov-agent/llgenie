# The planner skill dispatches each concluded red (#3398)

The 2026-11-30 00:34 tick loaded the per-PR tick step and still collapsed about thirty concluded reds into two cards. The skill paragraphs above that step said a lane with zero running tasks takes one red, a same-named failure is one assignment, and a board of reds is one shared cause.

`SKILL.md` now says a lane under 10 running cards takes the next unowned concluded red, one card per pull request. One running card does not finish the lane. A generator batch (engine pin, registry sync, image refresh) stays one assignment. `check-pr-acceptance`, `check-pr-acceptance-body`, and `check-pr-commit-checkboxes` do not. Collapse to one tracker only when the log shows one shared gate, the measured case being `ci-verdict` because `ci-scope` published no scope decision. The planner does not tick a box and does not push main.

`references/red-signal-triage.md` says each unticked acceptance box is that pull request's write-back, up to 10 cards on the reviewer. A stale-base rebase is the remedy only while the failing step is `check-pr-base` and the head does not contain the just-fetched origin/main.

The live host skill is the planner profile copy. It keeps the unmerged 10-worker sentences from #3392 and now carries these paragraphs. No other llgenie profile has that skill directory. Cache and scratch copies were not edited.
