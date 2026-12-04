# ci(zero-job-pending): the stalled-job watchdog's PR comment needs the pull-requests scope

Issue: [#5877](https://github.com/asimov-agent/llgenie/issues/5877)

## Why

`zero-job-pending.yml` runs two bot legs. The first, `make check-stalled-jobs FILE=1 CANCEL=1`,
cancels a job that has hung past its budget and posts ONE deduped comment on that run's PR. On
main head `c902d2f721307ebd5b6934d8c8410bf15a3f9a2c` (run `47298775344`, event `schedule`) the
cancel succeeded and the comment was refused:

```
FAILED to comment on PR #5048: GraphQL: Resource not accessible by integration (addComment)
STALLED-JOB DELIVERY: 0 new comment(s), 1 already named, 1 failed.
make: *** [mk/bots.mk:305: check-stalled-jobs] Error 3
```

The workflow's top-level `permissions:` block declares `contents: read`, `actions: write`,
`issues: write` and `checks: write` — but no `pull-requests: write`. A `gh issue comment` on a
**pull request** goes through GraphQL `addComment` on the pull-request node, which the job token
may only perform with the pull-requests scope. `ci-frozen-reaper.yml` posts the same kind of
comment to a PR and declares `pull-requests: write` (line 39); its comment on PR #5048 landed
(2026-12-03T16:41:15Z). The lane's own scope is what differs, not its code.

This is the class issue #3163 fixed for rebase-bot, and #3165 named the weak link: the
scope-vs-action invariant is only as good as the roster that asserts it, and the stalled-jobs
step was never in that roster.

## What Changes

- `.github/workflows/zero-job-pending.yml` declares `pull-requests: write`, with the reason and
  the measured run written beside the line.
- `tests/test_bot_write_tokens.py` gains a PR-comment roster containing the stalled-jobs step and
  asserts its job declares `pull-requests: write`, so the missing scope cannot return.
- No trigger, gate, cancel policy or credential changes. The watchdog's exit code stays 3 on a
  genuine delivery failure — the fix grants the scope, it does not swallow the failure.

## Impact

- Affected specs: `ci-bot-tokens` (ADDED requirement).
- Affected code: `.github/workflows/zero-job-pending.yml`, `tests/test_bot_write_tokens.py`.
