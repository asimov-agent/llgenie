# 2026-12-04 — the stalled-job watchdog could not comment on a PR: missing pull-requests scope

Issue: [#5877](https://github.com/asimov-agent/llgenie/issues/5877) (also
[#3163](https://github.com/asimov-agent/llgenie/issues/3163),
[#3165](https://github.com/asimov-agent/llgenie/issues/3165),
[#5052](https://github.com/asimov-agent/llgenie/issues/5052),
[#5057](https://github.com/asimov-agent/llgenie/issues/5057))

## What was verified

**The failure is the scope, not the code.** Run `47298775344` (main
`c902d2f721307ebd5b6934d8c8410bf15a3f9a2c`, event `schedule`, job `monitor`) cancelled
engine-build run `47277302429` and then printed:

```
FAILED to comment on PR #5048: GraphQL: Resource not accessible by integration (addComment)
STALLED-JOB DELIVERY: 0 new comment(s), 1 already named, 1 failed.
make: *** [mk/bots.mk:305: check-stalled-jobs] Error 3
```

The workflow's `permissions:` block granted `contents: read`, `actions: write`,
`issues: write`, `checks: write` — no `pull-requests: write`. `gh issue comment` on a
pull-request number is delivered through GraphQL `addComment` on the pull-request node,
which the job token may only mutate with the pull-requests scope. `ci-frozen-reaper.yml`
declares that scope (line 39) for the identical PR evidence comment, and its comment on
PR #5048 landed the same day. The two lanes differ only in the scope they ask for.

**Why the derived gate missed it.** `tests/test_bot_write_tokens.py` derives every step that
writes an issue and asserts `issues: write`. The watchdog is in that derived set and passes —
`issues: write` is genuinely granted. The invariant is blind to the *target* of the write: a
comment addressed to a pull request needs `pull-requests: write`, so a step that satisfies the
issue roster can still be refused.

## Decision

- Grant `pull-requests: write` in `zero-job-pending.yml`, with the measured run named inline.
- Add `PR_COMMENT_STEPS` to the roster and assert the scope plus the repo-scoped credential for
  every pull-request-commenting step, with a negative control that strips the scope and shows
  the assertion fails while `issues: write` remains — the exact shape of the original bug.
- The watchdog's exit code is unchanged: a real delivery failure still returns 3, so the lane
  still reddens when a comment genuinely cannot land.

## Current status

Landed as PR
[#5878](https://github.com/asimov-agent/llgenie/pull/5878); `pytest
tests/test_bot_write_tokens.py tests/test_stalled_job_watchdog.py -q` reports 22 passed on
the branch. The next scheduled `zero-job-pending` run is the live proof.
