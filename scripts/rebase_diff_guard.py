#!/usr/bin/env python3
"""Reject a rebase that collapses a pull request to an empty diff (issue #3404).

A rebase is only successful when it still carries the PR's contribution. This
helper measures BOTH counts on the same base ref, before and after the replay:

    commits = git rev-list --count <base>..<ref>
    files   = number of paths in git diff --name-only <base>..<ref>

A post-rebase zero in either count is a FAILED rebase: the measured counts are
printed and the caller must not push. Nothing here writes to git or to GitHub.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from proc import run_ok  # noqa: E402  the subprocess policy seam (issue #797)


def git(repo: Path, *args: str) -> str:
    """Run git in `repo`; a non-zero exit is a failure the caller must see."""
    proc = run_ok(["git", "-C", str(repo), *args])
    if proc.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed ({proc.returncode}): {proc.stderr.strip()}"
        )
    return proc.stdout


def resolve(repo: Path, ref: str) -> str:
    """Resolve a ref to a commit, failing closed on a typo or a missing fetch."""
    proc = run_ok(
        ["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"]
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(f"cannot resolve {ref} to a commit in {repo}")
    return proc.stdout.strip().splitlines()[0]


def counts(repo: Path, base: str, ref: str) -> tuple[int, int]:
    """(commit count, changed-file count) in base..ref."""
    commits = int(git(repo, "rev-list", "--count", f"{base}..{ref}").strip())
    # -z keeps a path containing whitespace from being counted as two files.
    raw = git(repo, "diff", "--name-only", "-z", f"{base}..{ref}")
    files = len([p for p in raw.split("\0") if p])
    return commits, files


def check(repo: Path, base: str, before: str, after: str) -> int:
    base_sha = resolve(repo, base)
    before_sha = resolve(repo, before)
    after_sha = resolve(repo, after)
    b_commits, b_files = counts(repo, base_sha, before_sha)
    a_commits, a_files = counts(repo, base_sha, after_sha)
    print(
        f"[rebase-diff-guard] base {base} = {base_sha[:12]}: "
        f"before {before} = {b_commits}c/{b_files}f -> "
        f"after {after} = {a_commits}c/{a_files}f"
    )
    if a_commits == 0 or a_files == 0:
        print(
            f"[rebase-diff-guard] FAILED rebase: post-rebase count is zero "
            f"({b_commits}c/{b_files}f -> {a_commits}c/{a_files}f); do not push"
        )
        return 1
    print("[rebase-diff-guard] OK: rebase preserved a non-empty diff")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check"])
    parser.add_argument("--base", required=True, help="base ref both counts are measured from")
    parser.add_argument("--before", required=True, help="PR head ref before the rebase")
    parser.add_argument("--after", required=True, help="replayed HEAD after the rebase")
    parser.add_argument("--repo", default=".", help="path to the checkout (default: cwd)")
    args = parser.parse_args(argv)
    try:
        return check(Path(args.repo).resolve(), args.base, args.before, args.after)
    except (RuntimeError, ValueError) as exc:
        print(f"[rebase-diff-guard] ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
