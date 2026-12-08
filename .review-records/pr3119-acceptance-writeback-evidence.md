# PR #3119 / issue #3118 — verdict-gated acceptance write-back evidence

Head judged: `b464c9d837ddc430a9873d9ee60f98a25bf02748` (branch agents/3118-changes-row, PR head == branch tip, stable before/after). Worktree `.wt3119`. Docs-only diff: `CHANGES.md` 1 row.

Failing step's own log read first: ci-scope `46081098346`, job `140780048322`, 23:12:44Z, head `b464c9d837dd`: `[check-pr-acceptance] 6 violation(s) · 0 non-red` — 3x "merged PR closes #3118 whose acceptance criterion is unchecked" (issue boxes 1-3 all `- [ ]`) + 3x "PR body closing #3118 leaves its own acceptance criterion unticked" (PR-body boxes 1-3 all `- [ ]`). Dispatch described only box 3, but the gate measured all 6 boxes unticked; I tick all 3 proven boxes on both sides.

Verdict: COMMENTED review `6094693713` at exact head `b464c9d8…` (read back state/commit_id, head unchanged). No formal APPROVE, no arm, no merge, no self-tick by me, no branch push, no gate weakening.

AC evidence at exact head:
- AC1 `python3 scripts/changes_index.py report` rc=0 → `997 fragment(s)…/ 997 row(s) parsed, 0 defect(s)` and `CHANGES.md: 997 row(s) committed, 997 rendered — current`.
- AC2 CHANGES.md contains row from `docs/changes.d/2026-11-27-architect-skill-live-ahead-versioning-3111.md`: grep count 1.
- AC3 `make -s check-docs` rc=0; `git diff --name-only origin/main...HEAD` = CHANGES.md only, no script/test/workflow/gate file.

PR body stamps: AGENTS `ba000e934… 109563b 1602l`, BASE `ba000e934…`, author allowlisted, open/not-draft/unarmed.

Writeback: `acceptance_writeback writeback --issue 3118 --proven 1,2,3 --verdict-ref "reviewer asimov-agent review 6094693713 head b464c9d8… command python3 scripts/changes_index.py report rc=0 b464c9d8…"` rc=0, PATCHED #3118. On-wire: 3 ticks/0 open, verdict ref x3. `_is_provable_tick` True for all 3.

PR body mirror: `gh pr edit 3119` with 3 boxes ticked + replayable `(proven: …)` markers. On-wire 3 ticks/0 open, verdict ref x3; local body gate rc=0; head unchanged. Progress comment `7231128338`.

Gates at head: ci-scope `46081098346` rerun -> check-run `140806009471` SUCCESS; log `[check-pr-acceptance] OK`. check-runs all green (scope, guard x3 w/ 1 skipped-as-expected, holds, record). Docs-only PR — no ci-verdict/linux fan-out selected. auto=false — planner arms once green; lane did not arm or merge.

Report: verdict id `6094693713`; check command `python3 scripts/changes_index.py report` rc=0, `make -s check-docs` rc=0; boxes ticked = issue #3118 1-3 (all 3, per gate; dispatch said box 3 only) + PR-body 3 mirrored; fresh scope `46081098346`/`140806009471` SUCCESS.

## Final read-back (post-write-back, both PRs merged by owner/planner)
- PR #3117 `closed merged=true` head `172870cb413c6c292cb3eaf31c06e3d696500e9e`; issue #3116 5 ticks / 0 open / verdict ref `6094526135` x5 — intact.
- PR #3119 `closed merged=true` head `b464c9d837ddc430a9873d9ee60f98a25bf02748`; PR body 3 ticks / 0 open / ref `6094693713` x3; issue #3118 3 ticks / 0 open / ref x3 — intact.
- Both merges and the trusted APPROVE `6094675777` were owner-side; this lane never armed, merged, or self-approved. Final PR comments `7231147189` (#3119), `7230634620` (#3117).
