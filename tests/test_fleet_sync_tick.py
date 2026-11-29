"""The fleet sync tick fast-forwards a clean worktree and refuses to touch a dirty one."""
from __future__ import annotations

import subprocess
from pathlib import Path

import scripts.fleet_sync_tick as tick


def _git(path: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, text=True)


def _repo(path: Path) -> None:
    path.mkdir()
    _git(path, "init", "-b", "main")
    _git(path, "config", "user.email", "tick@example.com")
    _git(path, "config", "user.name", "tick")
    (path / "README").write_text("one\n")
    _git(path, "add", "README")
    _git(path, "commit", "-m", "one")


def test_plan_never_fast_forwards_a_dirty_or_diverged_tree():
    assert tick.plan(True, "aaa", "bbb", True) == "held"
    assert tick.plan(False, "aaa", "aaa", True) == "current"
    assert tick.plan(False, "aaa", "bbb", True) == "ff"
    assert tick.plan(False, "aaa", "bbb", False) == "diverged"


def test_a_clean_behind_worktree_fast_forwards_and_a_dirty_one_is_left(tmp_path: Path):
    origin = tmp_path / "origin"
    _repo(origin)
    fleet = tmp_path / "fleet"
    subprocess.run(["git", "clone", str(origin), str(fleet)], check=True, capture_output=True)
    (origin / "README").write_text("two\n")
    _git(origin, "add", "README")
    _git(origin, "commit", "-m", "two")

    action, extra = tick.refresh(fleet, clone_if_missing=False)
    assert action == "ff", extra
    assert (fleet / "README").read_text() == "two\n"

    (origin / "README").write_text("three\n")
    _git(origin, "add", "README")
    _git(origin, "commit", "-m", "three")
    (fleet / "local-note").write_text("keep\n")
    action, extra = tick.refresh(fleet, clone_if_missing=False)
    assert action == "held", extra
    assert (fleet / "local-note").read_text() == "keep\n"
    assert (fleet / "README").read_text() == "two\n"
