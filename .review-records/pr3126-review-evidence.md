# PR #3126 / issue #3124 — review evidence (REQUEST CHANGES / NOT GREEN)

Dispatched head: eccc1a6e86412552ee60a4a905bc874e4f25ea72. Head moved mid-review to 10679c59378d14c3f0bdb2e84379ca24483b6156 (commit `fix(bots): register the outcome guard with the layering and phony wiring`); that commit touches none of the three defect sites. All evidence re-measured at 10679c59… before posting. Verdict comment `7238508886` (own-PR restriction blocks formal `gh pr review -r/-a`: `Review Can not request changes/approve on your own pull request`). Head stable before/after comment.

AC1 PASS in isolation: `verify-changed-path --no-gh --pre-head abc --post-head abc` rc=2 NO CHANGED PATH; with `--branch agent/issue-3124-backstop` rc=0.
AC2 FAIL in effect: all 7 workflows carry the step textually and test uses `expected <= actual`, but fix-bot.yml:351 `if: … pushed == 'true'` vs only writer line 312 `pushed=$(git rev-parse HEAD)` (SHA) => guard never runs; and all 7 set `BOT_OUTCOME_CHANGED: 'true'` (fix-bot:359, issue-bot:322, engine-bump:229, registry-sync:199, run-failure-reactor:137, rebase-bot:270, security-bot:113) => `check_bot_outcome.py:135 head_moved = … or changed is True` => durable always true. Probe at 10679c59… with post==pre/no branch/no PR/CHANGED=true: `{"durable_changed_path":true,"head_moved":true,"issue_branch_on_origin":false,"pr_names_issue":false}` rc=0.
AC3 FAIL: marker step fix-bot.yml:363-397 `if: always()`, line 395 writes `bot-done … fixed` on OUTCOME==success regardless of guard result.
AC4 FAIL: line 384 prints honest "head ref did not move" but line 395 still writes fixed — reproduces #3123.
AC5 PASS: `pytest -q tests/test_check_bot_outcome.py` 8 passed in 0.19s rc=0 at 10679c59…; tests use --no-gh and no CHANGED env, so wiring defect uncovered.

Fix named in comment: drop hardcoded CHANGED wires / derive from real pre-post; fix-bot if -> `always() && pr != ''`; gate `fixed` on guard outcome + post!=pre; add regression with CHANGED=true + pre==post.

Write-back withheld: 4/5 criteria unmet — ticking would be #1644 self-tick. No code changed, no gate weakened, no arm/merge, no live runs cancelled.

## Re-review at new head 2db2f2ec6cf593b99be22ffb7b74350eb07e21f8 (2026-11-28)
Head moved again via real fix commit `fix(bots): measure changed paths instead of asserting them in YAML` (2db2f2ec6). Re-measured from scratch at the exact new head; defect sites genuinely changed:
- `BOT_OUTCOME_CHANGED: 'true'` count across all workflows = 0 (was 7).
- fix-bot verify step gated on `steps.loop.outcome == 'success'` with real `steps.prehead.outputs.head` / `steps.posthead.outputs.head`; no hardcoded changed flag.
- marker at fix-bot.yml:395 gated on `FIXED = steps.verify-changed-path.outcome == 'success'` (was OUTCOME-only, `if: always()`).

Verdict at new head: NOT ALL FIVE PROVEN — write-back withheld. Comment `7239656015` (read back, names exact head).
- AC1 PASS (deterministic): `pytest -q tests/test_check_bot_outcome.py` 9 passed rc=0; no-change probe rc=2 `NO CHANGED PATH`, JSON `durable_changed_path=false`, stderr names marker refusal.
- AC4 PASS (deterministic): subset-assertion test `expected <= actual` + guard-before-marker ordering; `test_no_workflow_hardcodes_a_changed_path` passes; 7 workflows call helper, 0 hardcode signal.
- AC2/AC3/AC5 NOT PROVEN: each demands a live artifact (workflow_dispatch status/conclusion read-back; fix-bot run-id + comment read-back; end-to-end green-at-moved-head run). No such live run at this head. Code proof alone insufficient.
- CI at head 46146017579 in_progress, unit 140982257819 in_progress; scope 46146017582 failure is the expected pre-writeback red — failing job 140982179013 own log: `ci: a merged PR closes the issue #3124 whose acceptance criterion is unchecked` (items 3/4/5 `- [ ]`) + 5 PR-body boxes unticked (#2511), ending `make: *** [mk/gates.mk:151: check-pr-acceptance] Error 1`. No unit verdict exists — not called green.
- Unblock: live AC2/AC3/AC5 runs at this exact head, then re-verify and write back all five. No self-tick, gate weakening, new PR, arm/merge.
