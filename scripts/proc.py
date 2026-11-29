#!/usr/bin/env python3
"""The ONE subprocess policy seam for scripts/ (issue #797).

Before this module, ~30 scripts defined their own subprocess helper under five spellings
(`_run`, `_sh`, `_gh`, `run_gh`, `_cmd`) and disagreed on the only thing that matters — what a
non-zero exit does. Eleven never inspected `.returncode` (the failure was dropped), and two of those
turned a failed command into `""` (`detect_server._run`, `engine_skills._run`), which version/hardware
detection reads as the benign "no version" branch.

This module is that disagreement collapsed into four named policies. A caller states its policy by
naming the function — there is NO policy default and no `_run(cmd, check=None)` escape hatch:

- `run_text(cmd, ...) -> str` — give me stdout; a non-zero exit is a failure (raises `ProcError`).
- `run_ok(cmd, ...) -> CompletedProcess` — never raises on a non-zero exit; I inspect `rc/stdout/stderr`.
- `run_checked(cmd, ...) -> str` — give me stdout; a non-zero exit raises `ProcError` naming the
  command and its stderr (check-style, the shape the old checking wrappers hand-rolled).
- `run_live(cmd, ...) -> CompletedProcess` — pass the child's streams straight through as it runs
  (a long build's progress IS the log); same non-raising `rc` contract as `run_ok`.

`OSError`/`TimeoutExpired` are NEVER swallowed by any policy — they propagate, because a probe whose
command cannot even run is a louder failure than the caller acting on a value.

The drift gate in `make ci-unit` confines `subprocess.run`/`check_output`/`Popen` in `scripts/` to this
module (or to a line carrying `# proc-allow: <reason>`); see `scripts/check_proc_gate.py`.
"""
from __future__ import annotations

import os
import subprocess
from typing import Any, Sequence


# A single inherited env item beyond the kernel's per-string ceiling (MAX_ARG_STRLEN, 128 KiB on
# Linux) makes `execve` fail E2BIG however small argv is. Long-lived bot processes (e.g. pytest
# running the whole unit suite) can accumulate an oversized value from an earlier stage; if every
# subprocess inherits `dict(os.environ)` that one value kills ALL later writes (the #2395 class
# recurred as #3166, run 46211627486). Bound the env at the shared subprocess seam instead: small
# variables — tokens, proxy settings, fixture knobs — are preserved verbatim, only oversized ones
# are dropped, and an over-large aggregate is shed largest-value-first.
_ENV_VALUE_LIMIT = 32 * 1024
_ENV_TOTAL_LIMIT = 256 * 1024


def bounded_env(token: str | None = None) -> dict[str, str]:
    """Return an inherited env that cannot E2BIG `execve` (issue #3166).

    Optional `token` is applied as `GH_TOKEN` last, preserving the per-write token contract of the
    gh helpers that used to hand-roll `dict(os.environ); env["GH_TOKEN"] = token`.
    """
    env = {key: value for key, value in os.environ.items()
           if len(value.encode()) <= _ENV_VALUE_LIMIT}
    total = sum(len(k.encode()) + len(v.encode()) + 2 for k, v in env.items())
    if total > _ENV_TOTAL_LIMIT:
        for key, value in sorted(env.items(), key=lambda item: len(item[1]), reverse=True):
            if total <= _ENV_TOTAL_LIMIT:
                break
            total -= len(key.encode()) + len(value.encode()) + 2
            del env[key]
    if token:
        env["GH_TOKEN"] = token
    return env


class ProcError(RuntimeError):
    """A command exited non-zero (raised by the checked / text policies).

    Carries the returncode and both streams so a caller that must act on the failure does not have to
    re-run the command. `str(exc)` renders the command, the exit code and, when present, the stderr —
    the same shape the old per-module checking wrappers produced by hand.
    """

    def __init__(self, cmd: Sequence[str], returncode: int,
                 stdout: str = "", stderr: str = "") -> None:
        self.cmd = cmd
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        shown = " ".join(str(c) for c in cmd)
        detail = (stderr or stdout).strip() or "no output"
        super().__init__(f"{shown!r} exited {returncode}: {detail}")


def _cmd(cmd: Sequence[str], *, timeout: float | None, cwd: str | None,
         env: dict[str, str] | None, input: str | None = None) -> subprocess.CompletedProcess[str]:
    """Run `cmd` capturing both streams, propagating OSError/TimeoutExpired (never swallowed).
    An `input` is piped to the child's stdin; `None` keeps the inherited-stdin behavior."""
    return subprocess.run(list(cmd), capture_output=True, text=True,
                          timeout=timeout, cwd=cwd, env=env, input=input)


def run_live(cmd: Sequence[str], *, timeout: float | None = None,
             cwd: str | None = None, env: dict[str, str] | None = None,
             **_: Any) -> subprocess.CompletedProcess[str]:
    """Run `cmd`, streaming BOTH streams to the caller's own stdout/stderr in real time.

    This is the policy for a long-running command whose PROGRESS is the evidence while it runs — a
    cold engine compile, a build sweep: each line lands on the caller's terminal / CI log the moment
    the child writes it, instead of once at the end. The child inherits the caller's descriptors (no
    capture buffer), so a runaway build cannot be memory-bombed by its own output and the log can
    never be silent for the 30-60 minutes a HIP/nvcc compile takes (issue #2089).

    The exit-code contract is `run_ok`'s: a non-zero exit never raises, the caller inspects
    `returncode`. `OSError`/`TimeoutExpired` still propagate — a command that could not be run is not
    a return code. `stdout`/`stderr` on the returned process are `None` (they were not captured).
    """
    return subprocess.run(list(cmd), text=True, stdout=None, stderr=None,
                          timeout=timeout, cwd=cwd, env=env)


def run_ok(cmd: Sequence[str], *, timeout: float | None = None,
           cwd: str | None = None, env: dict[str, str] | None = None,
           input: str | None = None, **_: Any) -> subprocess.CompletedProcess[str]:
    """Run `cmd`; return the CompletedProcess. Never raises on a non-zero exit — the caller inspects.

    This is the policy for "failure is a branch I handle here": return rc/stdout/stderr and let the
    caller decide what a non-zero code means. `OSError`/`TimeoutExpired` still propagate (a command
    that cannot be run is not a return-code the caller can inspect).

    `input` is piped to the child's stdin — a caller that passes a request body (issue #2632:
    `gh api ... -F body=@-`) means the child to READ it, so the seam forwards it instead of
    swallowing it with the other unknown kwargs.
    """
    return _cmd(cmd, timeout=timeout, cwd=cwd, env=env, input=input)


def run_text(cmd: Sequence[str], *, timeout: float | None = None,
             cwd: str | None = None, env: dict[str, str] | None = None,
             input: str | None = None, **_: Any) -> str:
    """Run `cmd`; return its stdout. A non-zero exit raises `ProcError` (the command's failure is loud).

    This is the policy for "I want the text, and a failed command is a defect": version probes, decoded
    JSON, `gh api` output — sites that previously returned `""` for a failure and let the caller read
    it as "nothing printed". `input`, when given, is piped to the child's stdin.
    """
    r = _cmd(cmd, timeout=timeout, cwd=cwd, env=env, input=input)
    if r.returncode != 0:
        raise ProcError(cmd, r.returncode, r.stdout, r.stderr)
    return r.stdout


def run_checked(cmd: Sequence[str], *, timeout: float | None = None,
                cwd: str | None = None, env: dict[str, str] | None = None,
                input: str | None = None, **_: Any) -> str:
    """Run `cmd`; return its stdout. A non-zero exit raises `ProcError` naming the command + stderr.

    Check-style, the shape the old checking wrappers hand-rolled: the message names the command and its
    stderr so the failure is legible at the raise site. Prefer this over `run_text` when a caller wants
    the loud failure to carry the command and its stderr verbatim. `input`, when given, is piped to the
    child's stdin.
    """
    r = _cmd(cmd, timeout=timeout, cwd=cwd, env=env, input=input)
    if r.returncode != 0:
        raise ProcError(cmd, r.returncode, r.stdout, r.stderr)
    return r.stdout
