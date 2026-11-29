# 2026-11-29 — rebase-bot records its sweep with an issue-capable job token (issue #3163)

The rebase sweep made by `workflow_dispatch` at main `11681f11b4b1d28a79764fdb25c8d13bf228af2e` did its job correctly (`none` after 0 rebases, `rebased=0 failed=0 picked=0`), but run `46211597019`, `rebase` job `141186358864` ended `completed/failure`. Its own log says why:

```
[rebase-record] gh issue comment failed rc=1: GraphQL: Resource not accessible by integration (addComment)
make: *** [mk/bots.mk:9: rebase-sweep-record] Error 1
```

`.github/workflows/rebase-bot.yml` granted `contents: write` and `pull-requests: write` but no `issues: write`. The record step already runs with `GH_TOKEN: ${{ github.token }}`; `scripts/rebase_sweep_record.py` posts through plain `gh issue comment` with no token override, so the missing scope belongs to the job's own `GITHUB_TOKEN`. This is not #2954: that issue is the owner's decision about widening the `BUMP_TOKEN` PAT (which fails `...by personal access token`). `auto-merge.yml` already carries `issues: write` (the #2953 fix); this change brings rebase-bot.yml in line with it.

## What changed

- `.github/workflows/rebase-bot.yml` `permissions:` gains `issues: write`; `contents: write` and `pull-requests: write` stay as they were. No trigger, concurrency, token seam, gate or secret changed.
- `docs/BOTS.md` records the CI identity behind `make rebase-sweep-record`.

## Verification

Proof of the fix is a manual `workflow_dispatch` of rebase-bot at the fixed head: the `rebase` job reaches `completed/success` with no `addComment` line and a `[rebase-sweep ...]` comment lands on tracker #2652. Run/job ids and the head are recorded on issue #3163 and in the PR. A no-op sweep is the healthy state; a red bookkeeping step must no longer be indistinguishable from a failed rebase.

## Out of scope

- The `BUMP_TOKEN` PAT scope decision stays with the owner under #2954.
- Historical red rebase-bot runs stay as history; the fix applies to new heads.
