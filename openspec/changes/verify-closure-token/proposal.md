# Proposal: verify-closure-token

## Why

`auto-merge.yml`'s closure half of a landing — the step `verify the merged PR closed its issues (#5024)` —
runs `make verify-closure` with only `REPO` and `PR` in its `env:` block. `gh` therefore has no credential,
and every landing that merged correctly reddens its own run. Measured on the `main` tip
`cd7ab9dff22dd4107e5f72296a3c0f279374158e`, scheduled run `47309031061` (job `merge`, step 10 of 11,
2026-12-04T09:42:55Z, merged PR #5872):

```
[verify-closure] gh pr view 5872 --repo asimov-agent/llgenie --json state,closingIssuesReferences,mergeCommit
failed (4): gh: To use GitHub CLI in a GitHub Actions workflow, set the GH_TOKEN environment variable.
make: *** [mk/bots.mk:421: verify-closure] Error 1
```

Every other step in that job sets `GH_TOKEN` explicitly. The comment above the step claims the ambient
Actions token is enough; the run disproves it. The same class bit the trend-freshness gate (#4987) and the
code-review scan (#307).

## What changes

- The closure step gets the job's own `github.token`: the read needs no write, and issue #874's identity
  split keeps the owner PAT on the merge itself.
- The comment asserting "no token of its own" is replaced with the measurement.
- `tests/test_bot_write_tokens.py` gains a derived rule: a step that runs a make target whose recipe calls
  `gh` must declare a credential, so the next tokenless read is named before it lands (the #3165
  derive-from-the-tree method, not a literal roster).
- `tests/test_auto_merge.py`'s owner-PAT pin is scoped to the merge step. Measured on run 47313495941
  (job `linux / unit`, step 6): the assertion `GH_TOKEN: ${{ github.token }} not in block` reddened the
  battery against the correct read step — `test_the_merge_uses_the_owner_pat_and_a_make_target` pinned the
  whole FILE to one token, while #493's rule is about the merge. The pin now reads the merge step, and
  adds that every step given the job token must be a read.

## Impact

- Affected files: `.github/workflows/auto-merge.yml`, `tests/test_bot_write_tokens.py`
- Affected components: CI bot lanes
- Breaking changes: none
- Related issues: #5883 (this change), #5024 (the landing has two halves), #493 (why the merge keeps the PAT), #874 (two identities), #3165 (derived write-scope method)
