# 2026-11-29 — bound the environment handed to bot subprocesses so one leaked value cannot E2BIG every later write (issue #3166)

## The defect

The registry-sync change path red again at `main=11681f11b4b1d28a79764fdb25c8d13bf228af2e`
(run **46211627486**, sync job **141186450510**, step 9, `make test-unit`):

```
OSError: [Errno 7] Argument list too long: '/tmp/pytest-of-unknown/pytest-0/test_every_write_uses_the_toke0/gh'
7 failed, 4602 passed, 13638 deselected in 1169.03s (0:19:29)
make: *** [mk/tests.mk:24: test-unit] Error 1
```

This reopens the #2395 class: that fix scoped the *step secrets* off the change-path leg, but the
write chain still inherited the whole parent process environment. `issue_implementer._gh()` used
`env = dict(os.environ)`; `bot_preflight._git()`, `git_identity._git()` and `bot_claims._gh()`
spawned with no `env=` at all. One oversized value left in the long-lived pytest process by an
earlier stage makes every following `execve` fail E2BIG, whatever the step's token values are.
Because `test-unit` never went green, the gated `Open / update the sync PR` leg never fired.

An env value above `MAX_ARG_STRLEN` (128 KiB on Linux) cannot be *forwarded* by `docker run -e`
or by the runner itself — both go through `execve`, which rejects it on the launching side. It can
only originate **inside** a running process (`os.environ[...] = big`) and then be inherited by a
child. That is why scoping step secrets (#2395) could not close the class, and why the fix has to be
at the subprocess seam rather than the workflow env.

## What changed

`scripts/proc.py` gains `bounded_env(token=None)`, the one policy for subprocess environments:
drop inherited values over 32 KiB, shed the largest remaining values if the aggregate would exceed
256 KiB, preserve every ordinary variable verbatim (tokens, proxy settings, fixture knobs), and
apply a caller-supplied token as `GH_TOKEN` last — the #430 per-write token contract unchanged.
`issue_implementer.py`, `bot_preflight.py`, `git_identity.py` and `bot_claims.py` now pass
`env=bounded_env()` (or `bounded_env(token)`) at every subprocess call site in the write chain.
No check, gate, test, permission or workflow env is removed or weakened; the #2395 step scoping
stays exactly as it is.

`tests/test_bot_pr_tokens.py` gains `test_an_inherited_oversized_env_cannot_break_a_gh_write`:
it plants a 256 KiB value in the *parent* pytest process, calls the real `open_pr()` with the real
fake `gh` binary, and asserts all three writes happened in order with the right tokens and that the
child saw zero bytes of the leaked value. It asserts behaviour, not source text.

## Verification

- Negative control measured on the exact image `llgenie/test:latest`
  (`ghcr.io/asimov-agent/llgenie/test:faff8524969c`), with the fix stashed: `1 failed`,
  `OSError: [Errno 7] Argument list too long: 'git'`; restored: `1 passed`.
- The three originally-named tests plus the new control: `4 passed, 59 deselected`, rc=0.
- Full change-path unit suite at the PR head: see the PR body for the run id and count.
- `make openspec-validate NAME=gh-subprocess-env-bound-3166` passes; no gate weakened.

Issue: #3166
