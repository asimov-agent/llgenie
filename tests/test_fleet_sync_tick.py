"""The fleet sync tick fast-forwards past untracked files and leaves tracked edits."""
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


def test_a_clean_behind_worktree_fast_forwards_and_tracked_edits_hold(tmp_path: Path):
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
    assert action == "ff", extra
    assert (fleet / "local-note").read_text() == "keep\n"
    assert (fleet / "README").read_text() == "three\n"

    (origin / "README").write_text("four\n")
    _git(origin, "add", "README")
    _git(origin, "commit", "-m", "four")
    (fleet / "README").write_text("local\n")
    action, extra = tick.refresh(fleet, clone_if_missing=False)
    assert action == "held", extra
    assert (fleet / "README").read_text() == "local\n"
    assert (fleet / "local-note").read_text() == "keep\n"


def test_an_untracked_path_the_incoming_tree_replaces_is_left(tmp_path: Path):
    origin = tmp_path / "origin"
    _repo(origin)
    fleet = tmp_path / "fleet"
    subprocess.run(["git", "clone", str(origin), str(fleet)], check=True, capture_output=True)
    (origin / "incoming.txt").write_text("from-main\n")
    _git(origin, "add", "incoming.txt")
    _git(origin, "commit", "-m", "add incoming")
    (fleet / "incoming.txt").write_text("local-untracked\n")
    action, extra = tick.refresh(fleet, clone_if_missing=False)
    assert action == "held", extra
    assert "untracked would be overwritten" in extra
    assert (fleet / "incoming.txt").read_text() == "local-untracked\n"
    assert (fleet / "README").read_text() == "one\n"


def test_canonical_remote_follows_asimov_agent_not_the_fork(tmp_path: Path):
    origin = tmp_path / "origin"
    _repo(origin)
    fleet = tmp_path / "fleet"
    subprocess.run(["git", "clone", str(origin), str(fleet)], check=True, capture_output=True)
    _git(fleet, "remote", "set-url", "origin", "https://github.com/andyholst/llgenie.git")
    _git(fleet, "remote", "add", "upstream", "https://github.com/asimov-agent/llgenie.git")
    assert tick.canonical_remote(fleet) == "upstream"
    _git(fleet, "remote", "set-url", "origin", "https://github.com/asimov-agent/llgenie.git")
    assert tick.canonical_remote(fleet) == "origin"


def test_refresh_fast_forwards_upstream_when_origin_is_the_fork(tmp_path: Path, monkeypatch):
    real = tmp_path / "real"
    _repo(real)
    fork = tmp_path / "fork"
    subprocess.run(["git", "clone", str(real), str(fork)], check=True, capture_output=True)
    fleet = tmp_path / "fleet"
    subprocess.run(["git", "clone", str(fork), str(fleet)], check=True, capture_output=True)
    (real / "README").write_text("two\n")
    _git(real, "add", "README")
    _git(real, "commit", "-m", "two")
    _git(fleet, "remote", "add", "upstream", str(real))
    monkeypatch.setattr(tick, "canonical_remote", lambda _path: "upstream")
    action, extra = tick.refresh(fleet, clone_if_missing=False)
    assert action == "ff", extra
    assert (fleet / "README").read_text() == "two\n"


def _clone(origin: Path, dest: Path) -> None:
    subprocess.run(["git", "clone", str(origin), str(dest)], check=True, capture_output=True)


def test_host_copies_follow_the_repo_branch_until_main_has_the_file(tmp_path: Path):
    origin = tmp_path / "origin"
    _repo(origin)
    _git(origin, "checkout", "-b", "ci/fleet-sync-tick")
    (origin / "scripts").mkdir()
    (origin / "scripts" / "fleet_sync_tick.py").write_bytes(b"print('branch')\n")
    _git(origin, "add", "scripts/fleet_sync_tick.py")
    _git(origin, "commit", "-m", "script")
    _git(origin, "checkout", "main")
    clone = tmp_path / "clone"
    fleet = tmp_path / "fleet"
    _clone(origin, clone)
    _clone(origin, fleet)
    dest = tmp_path / "host" / "fleet_sync_tick.py"

    line = tick.install_script(fleet, clone, [dest])
    assert line.startswith("SCRIPT-SYNCED origin/ci/fleet-sync-tick"), line
    assert dest.read_bytes() == b"print('branch')\n"
    assert not (clone / "scripts" / "fleet_sync_tick.py").exists()
    head = subprocess.run(
        ["git", "-C", str(clone), "rev-parse", "--abbrev-ref", "HEAD"],
        check=True, capture_output=True, text=True,
    )
    assert head.stdout.strip() == "main"

    (origin / "scripts").mkdir(exist_ok=True)
    (origin / "scripts" / "fleet_sync_tick.py").write_bytes(b"print('main')\n")
    _git(origin, "add", "scripts/fleet_sync_tick.py")
    _git(origin, "commit", "-m", "on main")
    assert tick.refresh(clone, clone_if_missing=False)[0] == "ff"
    line = tick.install_script(fleet, clone, [dest])
    assert line.startswith("SCRIPT-SYNCED clone"), line
    assert dest.read_bytes() == b"print('main')\n"


def test_a_dirty_script_is_not_the_host_source(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("LLGENIE_FLEET_SYNC_BRANCH", "missing-branch")
    origin = tmp_path / "origin"
    _repo(origin)
    (origin / "scripts").mkdir()
    (origin / "scripts" / "fleet_sync_tick.py").write_bytes(b"print('committed')\n")
    _git(origin, "add", "scripts/fleet_sync_tick.py")
    _git(origin, "commit", "-m", "script")
    fleet = tmp_path / "fleet"
    clone = tmp_path / "clone"
    _clone(origin, fleet)
    _clone(origin, clone)
    (fleet / "scripts" / "fleet_sync_tick.py").write_bytes(b"print('dirty')\n")
    (clone / "scripts" / "fleet_sync_tick.py").unlink()
    dest = tmp_path / "host" / "fleet_sync_tick.py"
    line = tick.install_script(fleet, clone, [dest])
    assert line == "SCRIPT-NOT-ON-MAIN", line
    assert not dest.exists()


def test_fallback_fetches_canonical_bytes_when_origin_is_a_fork(tmp_path: Path):
    """A fork named origin must never become the source of the installed host script.

    Both remotes carry the branch with different bytes; the clone's main has no
    script, so only the fallback can supply it. The bytes installed must be the
    canonical remote's, and the source label must name that remote. Restoring the
    hard-coded `git fetch origin` makes the bytes assertion fail naming both blobs.
    """
    # The paths end in the real remote suffixes so canonical_remote() resolves by
    # URL, exactly as it does on a host clone — no monkeypatch of that function.
    canonical = tmp_path / "asimov-agent" / "llgenie"
    canonical.parent.mkdir(parents=True, exist_ok=True)
    _repo(canonical)
    fork = tmp_path / "andyholst" / "llgenie"
    fork.parent.mkdir(parents=True, exist_ok=True)
    _clone(canonical, fork)
    _git(fork, "config", "user.email", "tick@example.com")
    _git(fork, "config", "user.name", "tick")

    canonical_bytes = b"print('CANONICAL')\n"
    fork_bytes = b"print('FORK')\n"

    _git(canonical, "checkout", "-b", "ci/fleet-sync-tick")
    (canonical / "scripts").mkdir()
    (canonical / "scripts" / "fleet_sync_tick.py").write_bytes(canonical_bytes)
    _git(canonical, "add", "scripts/fleet_sync_tick.py")
    _git(canonical, "commit", "-m", "canonical branch script")
    _git(canonical, "checkout", "main")

    _git(fork, "checkout", "-b", "ci/fleet-sync-tick")
    (fork / "scripts").mkdir()
    (fork / "scripts" / "fleet_sync_tick.py").write_bytes(fork_bytes)
    _git(fork, "add", "scripts/fleet_sync_tick.py")
    _git(fork, "commit", "-m", "fork branch script")
    _git(fork, "checkout", "main")

    fleet = tmp_path / "fleet"
    _clone(fork, fleet)
    _git(fleet, "remote", "add", "upstream", str(canonical))
    assert tick.canonical_remote(fleet) == "upstream"
    assert not (fleet / "scripts" / "fleet_sync_tick.py").exists()

    dest = tmp_path / "host" / "fleet_sync_tick.py"
    line = tick.install_script(fleet, fleet, [dest])
    assert dest.read_bytes() == canonical_bytes, (
        f"canonical={canonical_bytes!r} fork={fork_bytes!r} "
        f"installed={dest.read_bytes()!r} line={line}"
    )
    assert "upstream/ci/fleet-sync-tick" in line, line

def test_runner_fast_forwards_a_clean_fleet_and_leaves_a_dirty_one(tmp_path: Path, monkeypatch, capsys):
    origin = tmp_path / "origin"
    _repo(origin)
    (origin / "agents" / "llgenie-demo").mkdir(parents=True)
    (origin / "agents" / "llgenie-demo" / "SOUL.md").write_text("soul\n")
    _git(origin, "add", "agents")
    _git(origin, "commit", "-m", "profile")
    checkout = tmp_path / "checkout"
    _clone(origin, checkout)
    monkeypatch.setenv("LLGENIE_MONITOR_UPSTREAM", str(origin))
    base = tmp_path / "runner"
    host_script = tmp_path / "host-script"
    host_script.write_bytes(b"leave-me\n")
    monkeypatch.setattr(tick, "host_copies", lambda: [host_script])

    assert tick.runner(checkout, base) == 0
    out = capsys.readouterr().out
    assert "CLONE-CURRENT" in out or "CLONE-FF" in out
    assert "WORKTREE-CURRENT" in out or "WORKTREE-FF" in out
    assert "SCRIPT-" not in out
    assert host_script.read_bytes() == b"leave-me\n"
    fleet = base / "fleet"
    assert (fleet / "README").read_text() == "one\n"

    (origin / "README").write_text("two\n")
    _git(origin, "add", "README")
    _git(origin, "commit", "-m", "two")
    (fleet / "local-note").write_text("keep\n")
    assert tick.runner(checkout, base) == 0
    out = capsys.readouterr().out
    assert "WORKTREE-FF" in out
    assert (fleet / "local-note").read_text() == "keep\n"
    assert (fleet / "README").read_text() == "two\n"
    assert (checkout / "README").read_text() == "two\n"
    assert host_script.read_bytes() == b"leave-me\n"
