# Change: bound proof heads, not prose shas (#3265)

## Why

Issue #3265 measured six rebased PRs whose ticked acceptance criteria name a proof head that is
not an ancestor of the live head (representative: guard job `141254663105` at #3188 head
`6145375b`, `mk/gates.mk:161`). The ordinary stale-head class already reds correctly. What did
not: the #3108 "flag it in the marker" escape counted **any** 7–40-hex token inside
`(proven: …)` as a proof head. A marker that said "rebased onto `<live sha>` but this proof was
not re-run" therefore passed, even though no measurement happened at that head. Reproduction
against `origin/main`'s `check_pr_acceptance.acceptance_verdict`: the same stale proof with that
prose token returned zero findings (GREEN); without it, `tick-stale-head-unflagged` (RED).

## What Changes

- Add `PROVEN_HEAD_REF` / `_bound_proof_heads` to `scripts/check_pr_acceptance.py`: only a sha
  bound by `head=<sha>`, `live_head=<sha>`, `proven_head=<sha>`, `at head <sha>`, or the
  `rc=<n> <sha>` measurement pair is a proof head. A bare sha in prose is not.
- Use the extractor in BOTH stale-head paths: the green-run path (run's LIVE `head_sha` is still
  judged independently) and the command+`rc`+`sha` path with no `run=`.
- Keep the #3108 ancestor rule, the #2288 live-run conclusion rules, and the sanctioned
  `live_head=<sha>` / `at head <sha>` escape intact. No gate step is skipped or weakened.
- Negative-control tests: a prose live sha must NOT rescue a stale command proof or a green run
  from another head; bound flags must still pass. Old tree: 2 failed / 1 passed; fixed tree:
  110 passed across three related suites.
- Add the #1123 note/index row trio with `$HOME`-independent prose (issue #2145).

## Benefit

A tick can no longer be laundered by mentioning the current head in a sentence while its actual
measurement belongs to a non-ancestor head. Reviewers keep one unambiguous way to flag a live
head inside a marker, and the gate's finding names that way.

## Not covered

- No hand-tick, no PR-body write, no rebase and no merge (#1644/#3265 ownership split).
- The six PRs' re-verdict/write-back stay with `llgenie-pr-reviever` (task `t_2a125083`).
