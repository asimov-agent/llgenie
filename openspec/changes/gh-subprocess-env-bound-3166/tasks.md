# gh-subprocess-env-bound-3166 — Tasks

Checklist of record. Bound the environment the bot write chain gives each subprocess so the #3166
recurrence of the #2395 E2BIG class cannot happen, and pin it with a behaviour-asserting negative
control. Issue #3166, measured at `origin/main=11681f11b4b1d28a79764fdb25c8d13bf228af2e`, run
46211627486 / job 141186450510 / step 9; rebased onto `12d4f1ce227eb991ec933764c5a83156619bce08`.

## Diagnosis (before the fix)

- [x] 1.1 Read the failing job's own log: the three E2BIG lines at 01:53:50Z and
      `7 failed, 4602 passed, 13638 deselected`, `make: *** [mk/tests.mk:24: test-unit] Error 1`.
- [x] 1.2 Re-read #2395's fix commit `c6bf305e` (PR #2442): it scoped the step secrets; it did not
      bound the env the write chain inherits. Reproduced the class in the exact image
      `llgenie/test:latest` (`faff8524969c`) with `HF_TOKEN`/`GITHUB_TOKEN`/`GH_TOKEN` forwarded.
- [x] 1.3 Locate the oversized value: a value above `MAX_ARG_STRLEN` (128 KiB) cannot be forwarded
      by docker/`execve` at all (measured: a 200 KiB `HF_TOKEN` cannot even be passed to the
      launching CLI), so it must originate INSIDE the long-lived pytest process and then be
      inherited by the child. CI masks values, so the variable name is unnameable there; the
      negative control plants a 256 KiB parent value and proves the inherited-env seam is the cause.

## Fix + negative control

- [x] 2.1 Added `bounded_env()` at the shared subprocess seam (`scripts/proc.py`) and used it in
      `issue_implementer.py`, `bot_preflight.py`, `git_identity.py` and `bot_claims.py`; token
      per write (#430) and step secret scoping (#2395) untouched.
- [x] 2.2 Added `tests/test_bot_pr_tokens.py::test_an_inherited_oversized_env_cannot_break_a_gh_write`.
      Proved the guard catches the bug: fix stashed → `1 failed`, `OSError: [Errno 7] Argument list
      too long: 'git'`; restored → `1 passed`. Asserts the real writes and zero child leakage.
- [x] 2.3 The three formerly-red suites plus the control: `4 passed, 59 deselected` in the exact
      image; full change-path `make test-unit` at the head recorded in the PR body.

## Docs + verification (final)

- [x] 3.1 `make openspec-validate NAME=gh-subprocess-env-bound-3166` passes; every task here ticked
      as verified.
- [x] 3.2 `agent-wiki/2026-11-29-gh-subprocess-env-bound-3166.md`, a one-row
      `docs/changes.d/2026-11-29-gh-subprocess-env-bound-3166.md`, and `make changes-index` land in
      the same atomic commit.
- [x] 3.3 `make check-docs` and the local change-path unit gate pass at the head; the commit carries
      the `AGENTS:`/`BASE:` pair measured at `12d4f1ce`, the PR is ready-for-review, closes #3166,
      and auto-merge is armed and read back before the final report.
