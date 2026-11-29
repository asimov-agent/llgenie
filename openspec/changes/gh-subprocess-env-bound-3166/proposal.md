# gh-subprocess-env-bound-3166 — bound the environment inherited by `gh` so a leaked oversized variable cannot E2BIG the change-path `test-unit` (issue #3166)

## Why

The registry-sync change path reds again at `main=11681f11b4b1d28a79764fdb25c8d13bf228af2e`
(run **46211627486**, job **141186450510**, step 9). Its own log says:

```
OSError: [Errno 7] Argument list too long: '/tmp/pytest-of-unknown/pytest-0/test_every_write_uses_the_toke0/gh'
7 failed, 4602 passed, 13638 deselected in 1169.03s (0:19:29)
make: *** [mk/tests.mk:24: test-unit] Error 1
```

The three E2BIG cases are the gh-spawning tests `tests/test_bot_pr_tokens.py::
test_every_write_uses_the_token_that_can_perform_it`, `::test_without_a_pat_the_legs_own_token_opens_the_pr`
and `tests/test_issue_implementer.py::test_open_pr_links_the_issue_and_never_merges`.
This is the same class closed in #2395 (PR #2442): that fix scoped the *job secrets* off the
change-path step, but `scripts/issue_implementer.py::_gh()` still hands the spawned `gh` process
`env=dict(os.environ)` — every variable left in the long-lived pytest process by any earlier test.
A single leaked value over the kernel per-string ceiling (`MAX_ARG_STRLEN`, 128 KiB on Linux) makes
`execve` fail with E2BIG regardless of how small the step's token env was. Because `test-unit` never
goes green, the gated `Open / update the sync PR` leg cannot fire and a real registry change never
opens its PR.

## What Changes

1. `_gh()` builds the child environment through a helper that **drops oversized inherited values**
   (per-value ceiling) and, if the aggregate is still large, drops the largest remaining values
   until the env fits well under `ARG_MAX`. Small variables — including the runner's token vars and
   the test fakes' fixture knobs — are preserved exactly as today, and the caller's explicit token
   still overrides `GH_TOKEN`. Nothing is skipped, no gate is relaxed, no secret is printed.
2. A negative-control unit test plants a leaked 256 KiB variable in the *parent* pytest process and
   calls the real `open_pr()` path with the real fake `gh` binary. It reds with `Argument list too
   long` on the current tree and greens on the fix; the fake records that the oversized value did
   **not** reach the child. This proves the seam, not a text assertion.
3. The change-path `make test-unit` gate stays exactly as it is; its own CI run proves green at the
   PR head.

## Capabilities

- **gh-subprocess-env**: every `gh` subprocess spawned by `scripts/issue_implementer.py` inherits a
  bounded environment, so no variable leaked into the pytest process by an earlier test can make a
  later write fail with `OSError: [Errno 7] Argument list too long`.

**Not covered:** the four non-E2BIG failures in run 46211627486 (`test_pick_matrix` ×2,
`test_registry_sync_trend`, `test_ci_publish_order`) are tracked in #1497 and are not this change's
objective. The live post-merge `workflow_dispatch` of registry-sync remains the rollout lane's
proof, as in #2395/#2485.

## Impact

No check, gate, test or permission is removed or weakened. The token-per-write behaviour of #430,
the step-level secret scoping of #2395 and the NO-SKIP policy are all unchanged.
