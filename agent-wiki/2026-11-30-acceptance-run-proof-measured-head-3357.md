# 2026-11-30 — a run-cited acceptance proof is judged by its measured head (#3357)

Measured at freshly fetched canonical `origin/main=e42b613640d1b3f9fe2e9f8f9b271e39cc00453c`
(AGENTS.md 109563 bytes / 1602 lines); branch `agent/issue-3357-work`, opened by
`llgenie-ci-pipelines-maintainer` for issue #3357. The failing job named in the issue was read first:
PR #3340 head `ecbe463b851f`, scope job `141423385386`, run `46287485399` printed `acceptance item 1 … is - [x] and its (proven: …) names head(s) 6a03, none equal to the current head ecbe463b851f or an ancestor of it (#2288/#3108)`.

## Defect

In `scripts/check_pr_acceptance.py`'s run-cited branch, `named` collected *every* hex token in the
`(proven: …)` marker except run ids. A tick citing a green run measured at a non-ancestor head and
appending `live_head=<current>` therefore satisfied `_proven_head_current(named, …)` and emitted
zero findings. Reproduced at this sha with a run lookup returning
`("completed", "success", "a"*40)` at `rev_sha="f"*40`: `findings: []`. The laundering was pinned
as correct by `tests/test_check_pr_acceptance.py:1036`. This is the run-cited half of the #3359
class; PR #3394 owns the distinct command+rc half and its own note says the run-cited path is
untouched.

## Change

A run-cited tick now derives proof heads from the cited run's **own** `head_sha` and from an
explicit `measured at` / `re-measured at head <sha>` clause. A `head=<sha>` / `live_head=<sha>`
token is a label, never a measurement. The blocking finding names the measured head and tells the
producer to re-measure. The red-run refusal (#2288), unreadable/unfinished-run handling, the
#3108 ancestor rule, the CLI finding title, and the command+rc branch are unchanged.

## Proof

- Fixed tree: `pytest tests/test_check_pr_acceptance.py -q` → 94 passed, rc=0 (script sha256 `5d5025ffc573822b6ef7529a18799c17b90b36eb095907dfaa037ac856fb0c5c`).
- Negative control at the pre-fix script sha256 `9cd275d2433a511173ae8a0b378eba4aabe6eb68e2585caaac288ff971934f7a`: the relabelled-run test failed with `AssertionError: []`, the three green controls passed — 1 failed, 3 passed, 90 deselected, rc=1. Restoring the fixed script returns all 94 to green.
- `#3357` is closed by this change only after the ready-for-review PR is pushed; no merge, no push
  to main, no hand-tick, no gate weakening, no rebase of another lane's branch, no worktree prune.
