#!/usr/bin/env python3
"""The empty-diff guard fails a rebase that erased the PR's diff (issue #3404).

Real git repositories, real commits: the guard is exercised against trees, not
against mocked counts. Two negative controls matter — a zero-file result WITH
a commit left must fail too, and an unresolvable ref must fail closed.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from scripts import rebase_diff_guard as guard_module

REPO = Path(__file__).resolve().parent.parent
GUARD = REPO / "scripts" / "rebase_diff_guard.py"


def measured_counts(out: str) -> tuple[int, int, int, int]:
    """Parse the before/after counts the guard reports, whatever the ref names are."""
    match = re.search(
        r"before \S+ = (\d+)c/(\d+)f -> after \S+ = (\d+)c/(\d+)f", out
    )
    assert match, out
    return tuple(int(part) for part in match.groups())  # type: ignore[return-value]


def git(root: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def make_repo(tmp_path: Path) -> tuple[Path, str]:
    root = tmp_path / "pr-repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "checkout", "-qb", "main")
    git(root, "config", "user.name", "Asimov Agent")
    git(root, "config", "user.email", "support@docondee.com")
    (root / "base.txt").write_text("base\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "base")
    base = git(root, "rev-parse", "HEAD")
    (root / "feature.txt").write_text("feature\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "feature")
    git(root, "branch", "pr-before")
    return root, base


def run_guard(root: Path, base: str, before: str, after: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "python3", str(GUARD), "check",
            "--base", base,
            "--before", before,
            "--after", after,
            "--repo", str(root),
        ],
        capture_output=True,
        text=True,
    )


def test_the_guard_library_path_reports_the_same_verdict(tmp_path: Path, capsys) -> None:
    """Given the same collapsed tree, the importable guard agrees with the CLI."""
    root, base = make_repo(tmp_path)
    git(root, "branch", "collapsed", base)

    # When the library entry point is called the way the rebase bot will call it
    result = guard_module.check(root, base, "pr-before", "collapsed")
    out = capsys.readouterr().out

    # Then it reports the same failed counts without touching git state
    assert result == 1, out
    assert measured_counts(out) == (1, 1, 0, 0), out


def test_a_collapsed_rebase_is_a_failure_with_measured_counts(tmp_path: Path) -> None:
    """Given a 1-commit/1-file PR replayed onto the base with an empty result."""
    root, base = make_repo(tmp_path)
    git(root, "branch", "collapsed", base)

    # When the guard measures the before and after trees
    result = run_guard(root, base, "pr-before", "collapsed")
    out = result.stdout + result.stderr

    # Then it is a FAILED rebase and the counts before AND after are quoted
    assert result.returncode == 1, out
    assert measured_counts(out) == (1, 1, 0, 0), out
    assert "FAILED rebase" in out, out
    assert "do not push" in out, out


def test_a_preserved_diff_is_not_affected(tmp_path: Path) -> None:
    """Given a PR whose replay keeps its one commit and one file."""
    root, base = make_repo(tmp_path)

    # When the guard measures the untouched replay
    result = run_guard(root, base, "pr-before", "pr-before")
    out = result.stdout + result.stderr

    # Then it passes, reports both counts, and leaves the push path alone
    assert result.returncode == 0, out
    assert measured_counts(out) == (1, 1, 1, 1), out
    assert "OK: rebase preserved a non-empty diff" in out, out


def test_a_commit_with_zero_changed_files_is_also_a_collapse(tmp_path: Path) -> None:
    """Given a replay that kept a commit but lost every changed file."""
    root, base = make_repo(tmp_path)
    git(root, "checkout", "-qb", "empty-commit", base)
    git(root, "commit", "-q", "--allow-empty", "-m", "empty replay")
    git(root, "checkout", "-q", "main")

    # When the guard measures the before and after trees
    result = run_guard(root, base, "pr-before", "empty-commit")
    out = result.stdout + result.stderr

    # Then the zero FILE count fails the rebase even though commits remain
    assert result.returncode == 1, out
    assert measured_counts(out) == (1, 1, 1, 0), out
    assert "FAILED rebase" in out, out


def test_a_missing_ref_fails_closed(tmp_path: Path) -> None:
    """Given a before ref that was never fetched, the guard must not invent counts."""
    root, base = make_repo(tmp_path)

    # When the guard is asked about a ref that does not resolve
    result = run_guard(root, base, "refs/remotes/fork/never-fetched", "pr-before")
    out = result.stdout + result.stderr

    # Then it refuses with an error rather than reporting a pass
    assert result.returncode == 2, out
    assert "cannot resolve" in out, out
