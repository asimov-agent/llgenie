#!/usr/bin/env python3
"""Prove the secret scanners work — a planted credential MUST be caught (issue #360, #3170).

A scanner that silently does nothing is a false green: `make secret-scan` would exit zero on a tree
that carries a live key, and every reviewer would read that zero as "clean". This script plants a
**fake** credential (a `ghp_` shape that belongs to no account) in a temporary directory, points the
same scanner image and config at it, and fails unless the scan exits non-zero. It then removes the
plant and asserts the same scan is clean, so the exit code cannot be stuck at 1 either.

It also proves the HISTORY half (issue #3170), which the working-tree scan cannot see: in a real
temporary git repository it commits the fake value, commits its removal so HEAD is clean, and then
requires `gitleaks git` (the exact command `make secret-scan-history` runs) to fail while the clean
tree at HEAD passes `gitleaks dir`. Without that pair, a wired history step could be a false green.
It then proves the SCOPE of that history scan (issue #4992): a credential planted on a side branch
that never merges into HEAD must not red the landing-chain scan (`--log-opts "HEAD --first-parent"`)
while the unscoped scan still finds it — the verdict reads what landed, not which refs are open.

Nothing is written into the repository: the plants live under a temp dir, are removed in a `finally`,
and the value is never printed (a scanner's output is redacted, and this script prints only the
verdict).

Usage:
    python3 scripts/secret_scan_self_test.py            # real scanner, real config, planted values
    python3 scripts/secret_scan_self_test.py --docker docker
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CONFIG = REPO / ".gitleaks.toml"
#: The digest-pinned scanner, identical in `scripts/secret_scan.py`, the Makefile and here; the
#: `check-gitleaks-pin` gate refuses any divergence between those sites (issue #2235).
GITLEAKS_IMAGE = "ghcr.io/gitleaks/gitleaks@sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f"
#: A `ghp_`-shaped value that is not a credential: the scanner's own rule for a GitHub PAT fires on
#: the shape, which is exactly what this proves. Never a live token.
PLANT = "ghp_" + "SelfTest0123456789abcdefGHIJKLMNOP"  # 36-char body, like a real PAT


def _scan(docker: str, target: Path) -> subprocess.CompletedProcess:
    """The working-tree scan: the same `dir` invocation `make secret-scan` uses."""
    return subprocess.run(  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
        [docker, "run", "--rm", "-v", f"{target}:/scan:rw", "-v", f"{CONFIG}:/cfg.toml:ro",
         GITLEAKS_IMAGE,
         "dir", "/scan", "--config", "/cfg.toml", "--redact", "--no-banner", "--exit-code", "1"],
        capture_output=True, text=True, timeout=300)


def _git_scan(docker: str, repo: Path, scope: str | None = "HEAD --first-parent") -> subprocess.CompletedProcess:
    """The history scan: the same `git /repo` invocation `_secret-scan-history` uses. `scope=None`
    runs gitleaks unscoped (every ref), which is what the scope control compares against."""
    opts = ["git", "/repo", "--config", "/repo/.gitleaks.toml"]
    if scope:
        opts += ["--log-opts", scope]
    return subprocess.run(  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
        [docker, "run", "--rm", "-v", f"{repo}:/repo:rw", "-w", "/repo", GITLEAKS_IMAGE] + opts +
        ["--redact", "--no-banner", "--exit-code", "1"],
        capture_output=True, text=True, timeout=300)


def _git(docker_dir: Path, *args: str) -> None:
    """A git command against the temporary repository; no host repository is touched."""
    subprocess.run(["git", "-C", str(docker_dir), *args], check=True, capture_output=True, text=True)  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)


def _history_control(docker: str) -> int:
    """Credential in an earlier commit, absent from HEAD: tree green, history red, value redacted."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        repo = root / "history-repo"
        repo.mkdir()
        (repo / ".gitleaks.toml").write_bytes(CONFIG.read_bytes())
        (repo / "README.txt").write_text("clean tree\n")
        _git(repo, "init", "-q")
        _git(repo, "config", "user.email", "selftest@example.invalid")
        _git(repo, "config", "user.name", "secret-scan-self-test")
        _git(repo, "add", ".gitleaks.toml", "README.txt")
        _git(repo, "commit", "-qm", "clean base")

        planted = repo / "leaked.env"
        planted.write_text(f"HISTORY_TOKEN={PLANT}\n")
        try:
            _git(repo, "add", "leaked.env")
            _git(repo, "commit", "-qm", "plant value in history")
        finally:
            planted.unlink(missing_ok=True)
        _git(repo, "add", "-A")
        _git(repo, "commit", "-qm", "remove value from HEAD")

        # `make secret-scan` reads the committable set, i.e. the files at HEAD — not `.git`. Export
        # those files to a sibling directory so the working-tree scan cannot see the git objects.
        tree = root / "history-head-tree"
        tree.mkdir()
        (tree / ".gitleaks.toml").write_bytes(CONFIG.read_bytes())
        (tree / "README.txt").write_text("clean tree\n")
        clean = _scan(docker, tree)
        if clean.returncode != 0:
            print(f"[secret-scan-self-test] FATAL: HEAD is clean but the working-tree scan reds "
                  f"(exit {clean.returncode}) — the history control is not isolated.", file=sys.stderr)
            return 1

        caught = _git_scan(docker, repo)
        if caught.returncode == 0:
            print("[secret-scan-self-test] FATAL: a credential in an earlier commit did NOT red the "
                  "history scan — `make secret-scan-history` would be a false green.", file=sys.stderr)
            return 1
        if PLANT in (caught.stdout + caught.stderr + clean.stdout + clean.stderr):
            print("[secret-scan-self-test] FATAL: the scanner printed the planted value unredacted.",
                  file=sys.stderr)
            return 1
        print(f"[secret-scan-self-test] history: value in an earlier commit reds the history scan "
              f"(exit {caught.returncode}) while HEAD is clean and green (exit {clean.returncode}), "
              f"value never printed")
    return 0


def _scope_control(docker: str) -> int:
    """Prove the landing-chain scope in both directions (issue #4992): a credential committed on a
    side branch that never merges into HEAD must NOT red the scoped scan, while the unscoped scan
    of the same repository must still red it. A gate that silently scanned every ref would pass
    this control in reverse; a gate that scanned nothing would fail the unscoped leg."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "scope-repo"
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        _git(repo, "config", "user.name", "self-test")
        _git(repo, "config", "user.email", "self-test@example.invalid")
        (repo / ".gitleaks.toml").write_bytes(CONFIG.read_bytes())
        (repo / "clean.txt").write_text("nothing here\n")
        _git(repo, "add", ".gitleaks.toml", "clean.txt")
        _git(repo, "commit", "-q", "-m", "clean base")

        _git(repo, "checkout", "-q", "-b", "leak-side")
        (repo / "leaked.env").write_text(f"GITHUB_TOKEN={PLANT}\n")
        _git(repo, "add", "leaked.env")
        _git(repo, "commit", "-q", "-m", "side branch plant, never landed")
        _git(repo, "checkout", "-q", "main")

        scoped = _git_scan(docker, repo)
        if scoped.returncode == 0:
            unscoped = _git_scan(docker, repo, scope=None)
            if unscoped.returncode == 0:
                print("[secret-scan-self-test] FATAL: the unscoped scan missed the side-branch plant — "
                      "the scanner itself is broken, so the scope assertion proves nothing.", file=sys.stderr)
                return 1
            print(f"[secret-scan-self-test] scope control OK: the side-branch plant is out of the "
                  f"landing chain (scoped exit 0) and still found unscoped (exit {unscoped.returncode})")
            return 0
        print("[secret-scan-self-test] FATAL: the scoped landing-chain scan flagged a commit that "
            "never landed on HEAD — the scope is not the landing chain (issue #4992).", file=sys.stderr)
        return 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="A planted credential must be caught by the scanner.")
    ap.add_argument("--docker", default="docker", help="the container runtime to use (default: docker)")
    args = ap.parse_args(argv)

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        planted = work / "planted.env"
        planted.write_text(f"GITHUB_TOKEN={PLANT}\n")
        try:
            caught = _scan(args.docker, work)
        finally:
            planted.unlink(missing_ok=True)

        if caught.returncode == 0:
            print("[secret-scan-self-test] FATAL: the scanner did NOT catch a planted credential — "
                  "`make secret-scan` is a false green (exit 0 on a tree it should flag).", file=sys.stderr)
            return 1
        if PLANT in (caught.stdout + caught.stderr):
            print("[secret-scan-self-test] FATAL: the scanner printed the planted value unredacted.",
                  file=sys.stderr)
            return 1
        print(f"[secret-scan-self-test] planted credential caught (exit {caught.returncode}), value "
              f"never printed")

        clean = _scan(args.docker, work)
        if clean.returncode != 0:
            print(f"[secret-scan-self-test] FATAL: the same directory is still flagged after the plant "
                  f"was removed (exit {clean.returncode}) — the scan cannot be clean.", file=sys.stderr)
            return 1
        print("[secret-scan-self-test] OK: the planted credential is caught and the clean tree is green.")

    # The history path is the half the working-tree scan cannot prove (issue #3170), and the scope
    # control proves the history scan reads the landing chain and nothing else (issue #4992).
    rc = _history_control(args.docker)
    if rc:
        return rc
    return _scope_control(args.docker)


if __name__ == "__main__":
    raise SystemExit(main())
