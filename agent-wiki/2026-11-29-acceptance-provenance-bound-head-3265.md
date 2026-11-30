# Bound proof heads, not prose shas (issue #3265)

Branch `fix/3265-acceptance-provenance-gate`, cut from freshly fetched `origin/main@ac0eccf5936732cb58d1a581a00004cd96c9403c` (AGENTS.md 109563 b / 1602 l, unchanged from the dispatch's `a08421b97` pin).

## What changed

- `scripts/check_pr_acceptance.py` now binds proof heads with `PROVEN_HEAD_REF`: `head=`, `live_head=`, `proven_head=`, `at head`, or the `rc=<n> <sha>` pair. A 7–40-hex token that occurs only in prose inside `(proven: …)` is no longer a proof head.
- Both stale-head paths use the extractor: the green-run path (whose run LIVE `head_sha` is still judged independently) and the command+`rc`+`sha` path with no `run=`.
- The #3108 ancestor rule, the sanctioned `live_head=`/`at head` flag and the #2288 red/unreadable-run rules are unchanged. No gate step is skipped or weakened.
- Negative-control tests prove both directions: with the old script 2 new tests fail (prose laundering passes) and the bound-control passes; with the fix 110 tests pass across `test_check_pr_acceptance.py`, `test_pr_body_write.py` and `test_engine_bump_pr_body.py`.

## Why

Issue #3265 measured six rebased PRs whose ticks name proof heads that are not ancestors of the live head (representative guard job `141254663105` at #3188 head `6145375b`, `mk/gates.mk:161`). The ordinary stale-head class reds correctly; the defect was the escape hatch. A marker reading "rebased onto `<live sha>` but this proof was not re-run" passed with zero findings because the gate treated every hex-shaped token as a bound head. The fix keeps the escape but requires it to be spelled as a token, not a sentence.

## Verification

- Old-tree control: `git stash push -- scripts/check_pr_acceptance.py`, then `pytest -k 'prose_live_sha or bound_at_head'` → `2 failed, 1 passed, 83 deselected`.
- Fixed tree: `pytest tests/test_check_pr_acceptance.py tests/test_pr_body_write.py tests/test_engine_bump_pr_body.py -q` → `110 passed`.
- Pure production-seam probe at `rev=aaaa…`: stale command proof, stale command proof + prose live sha, green run at another head, and green run + prose live sha all emit `tick-stale-head-unflagged`; `live_head=<rev>` and `rc=0 <rev>` stay clean.

## Not covered

- No hand-tick, no PR-body write, no rebase, no merge and no push to main (#1644; the #3265 ownership split).
- The six PRs' re-verdict/write-back belong to `llgenie-pr-reviever` (task `t_2a125083`); this PR only owns the gate.
