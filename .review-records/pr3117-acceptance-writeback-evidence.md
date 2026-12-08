# PR #3117 / issue #3116 — verdict-gated acceptance write-back evidence

Head judged: `172870cb413c6c292cb3eaf31c06e3d696500e9e` (branch fix/3116-forced-dispatch-cap, PR head == branch tip, stable before/after). Live main API == ref `ba000e93`. Worktree `.wt3117`.

Failing step's own log read first: ci-scope `46075032622`, job `140760696855`, 22:12:00Z, head `172870cb413c`: `[check-pr-acceptance] 10 violation(s) · 0 non-red` (5x merged PR closes #3116 with unchecked criterion + 5x PR body closing #3116 leaves criterion unticked). Root cause: issue #3116 5 boxes all `- [ ]`, PR-body ticks landed 22:13:20 after the 22:12 scope measurement. (Planner-cited run 46074812489 was at earlier head c0be1a88, 1 violation.)

Verdict: COMMENTED review `6094526135` at exact head `172870cb413c6c292cb3eaf31c06e3d696500e9e` (read back state/commit_id). No formal APPROVE (self-review excluded), no arm, no merge, no self-tick by me, no branch push, no gate weakening.

AC evidence at exact head (`.wt3117`, PATH venv):
- AC1 forced-at-cap fails loudly: pytest focused 2 passed rc=0; `test_forced_issue_at_the_cap_fails_loudly_naming_issue_and_cap` asserts SystemExit code!=0, ::error:: #99 / 3/3, no vehicle.
- AC2 seam suite covers both branches: `pytest -q tests/test_issue_implementer.py` 56 passed rc=0; negative control (no-force at cap) does NOT raise, rc=0 action=cap.
- AC3 automatic cap unchanged: `return {"action":"cap","count":n,"issue":None}`; test passes (in 2/56 above).
- AC4 visible signal: run 46074821179 job 140760008932 log line 247 `##[error]forced issue #3116 was dropped by the daily cap (action=cap, 3/3); refusing a green run with no vehicle (#3116)`.
- AC5 docs/stamps: note trio present (agent-wiki/2026-11-27-forced-dispatch-cap-3116.md, docs/changes.d/…, CHANGES.md); `make -s check-docs` rc=0; AGENTS:/BASE: stamps; author allowlisted; open/not-draft/unarmed.

Writeback: `acceptance_writeback writeback --issue 3116 --proven 1,2,3,4,5 --verdict-ref "reviewer asimov-agent review 6094526135 head 172870cb4… command pytest -q tests/test_issue_implementer.py rc=0 172870cb4…"` rc=0, PATCHED #3116. On-wire: 5 ticks/0 open, verdict ref x5, rc-proof x5. First writeback attempt used a ref with only reviewer/review/sha and was correctly red-flagged by scope as `tick-unprovable` (no `rc=`/run); fixed by adding `command … rc=0 <sha>`; `_is_provable_tick` then True for all 5.

PR body: was already 5 ticks/0 open (landed 22:13:20). Added `OPENSPEC: issue-bot-cap-by-branch` line after scope flagged `check-pr-openspec-change` (product-code diff with no OPENSPEC line); gate rc=0; on-wire openspec=1, ticks=5/0, head unchanged.

Gates at head: ci-scope 46075032622 reruns -> final check-run `140799212349` SUCCESS; log `[check-pr-acceptance] OK — every closed issue's ## Acceptance criteria is checked or named out of scope`. Full CI 46075033581 completed SUCCESS (unit job 140799510423 ~19min, log BlobNotFound mid-run -> retrievable at completion). ci-verdict stale attempt-1 `140799543992` failure (judged run when scope was failure) superseded by fresh `140804993670` SUCCESS after CI concluded. All check-runs at head green (scope, guard x3, ci-images, ci-verdict, holds, linux/{unit,agents-read,lint,install,openspec,top-tier,cpu-health}, record). auto=false — planner arms auto-merge once green; lane did not arm or merge.

Report: review id 6094526135; check command `pytest -q tests/test_issue_implementer.py` rc=0 (focused 2 passed, full 56 passed), `make -s check-docs` rc=0; boxes ticked = issue #3116 all 5; fresh scope run 46075032622 / check-run 140799212349 SUCCESS; fresh ci-verdict 140804993670 SUCCESS.
