#!/usr/bin/env python3
"""Keep the fleet worktree and the llgenie profiles current with the repo (host tick).

The canonical copy is this file in asimov-agent/llgenie. `make fleet-sync-tick-install`
copies it byte-identically onto ~/.hermes/scripts/fleet_sync_tick.py, and the planner
cron `llgenie-fleet-sync-tick` runs that copy with --no-agent. Each run then:

1. Fast-forwards the clean monitor clone (~/.hermes/checkouts/llgenie-main) to origin/main.
2. Fast-forwards ~/repository/git/llgenie only when that checkout is clean and behind.
   A dirty or diverged checkout is named and left untouched.
3. Syncs every llgenie-* profile that exists both in the clone's agents/ tree and under
   ~/.hermes/profiles by calling scripts/agent_profile_sync.py with no --force. A
   truncated tree or a live file newer than the tree is refused by that script and
   reported, not overwritten.
4. If the refreshed clone now carries this script and the host copies differ, copies
   the clone's file over the host copies so the next tick runs the reviewed script.

Stdout is one stable line per action. Nothing is reset, force-pushed, or merged.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

CLONE_DEFAULT = Path.home() / ".hermes" / "checkouts" / "llgenie-main"
REPO_DEFAULT = Path.home() / "repository" / "git" / "llgenie"
PROFILES_DEFAULT = Path.home() / ".hermes" / "profiles"
UPSTREAM = os.environ.get("LLGENIE_MONITOR_UPSTREAM", "https://github.com/asimov-agent/llgenie.git")


def host_copies() -> list[Path]:
    home = Path.home()
    return [
        home / ".hermes" / "scripts" / "fleet_sync_tick.py",
        home / ".hermes" / "profiles" / "llgenie-planner" / "scripts" / "fleet_sync_tick.py",
    ]


def git(cwd: Path | None, *args: str, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    cmd = ["git", *(("-C", str(cwd)) if cwd else ()), *args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)  # proc-allow: standalone host copy; scripts/proc.py is not importable at the installed path (issue #797)


def detail(proc: subprocess.CompletedProcess[str]) -> str:
    return (proc.stderr or proc.stdout or "").strip().splitlines()[0] if (proc.stderr or proc.stdout) else f"git exit {proc.returncode}"


def plan(dirty: bool, head: str, main: str, ancestor: bool) -> str:
    """What to do with a checkout. Never 'ff' a dirty or diverged tree."""
    if dirty:
        return "held"
    if head == main:
        return "current"
    if ancestor:
        return "ff"
    return "diverged"


def _dirty(path: Path) -> bool:
    return bool(git(path, "status", "--porcelain").stdout.strip())


def _sha(path: Path, rev: str) -> str:
    return git(path, "rev-parse", rev).stdout.strip()


def _ancestor(path: Path, older: str, newer: str) -> bool:
    return git(path, "merge-base", "--is-ancestor", older, newer).returncode == 0


def refresh(path: Path, *, clone_if_missing: bool) -> tuple[str, str]:
    """Return (action, extra). action is current|ff|held|diverged|fail."""
    if not (path / ".git").exists():
        if not clone_if_missing:
            return "fail", f"missing {path}"
        path.parent.mkdir(parents=True, exist_ok=True)
        cloned = git(None, "clone", UPSTREAM, str(path), timeout=600)
        if cloned.returncode != 0:
            return "fail", detail(cloned)
    fetched = git(path, "fetch", "origin", "main")
    if fetched.returncode != 0:
        return "fail", f"fetch: {detail(fetched)}"
    head, main = _sha(path, "HEAD"), _sha(path, "origin/main")
    action = plan(_dirty(path), head, main, _ancestor(path, "HEAD", "origin/main"))
    if action == "ff":
        merged = git(path, "merge", "--ff-only", "origin/main")
        if merged.returncode != 0:
            return "fail", f"ff-only: {detail(merged)}"
        return "ff", f"{head[:12]}..{main[:12]}"
    if action == "held":
        behind = git(path, "rev-list", "--count", "HEAD..origin/main").stdout.strip() or "?"
        return "held", f"dirty behind={behind}"
    if action == "diverged":
        return "diverged", f"head={head[:12]} origin/main={main[:12]}"
    return "current", head[:12]


def profile_names(clone: Path, profiles: Path) -> list[str]:
    agents = clone / "agents"
    if not agents.is_dir():
        return []
    names = []
    for path in sorted(agents.iterdir()):
        if path.is_dir() and path.name.startswith("llgenie-") and (profiles / path.name).is_dir():
            names.append(path.name)
    return names


def sync_profile(clone: Path, name: str) -> str:
    script = clone / "scripts" / "agent_profile_sync.py"
    if not script.is_file():
        return f"SYNC-SKIP {name} no agent_profile_sync.py on the clone"
    proc = subprocess.run(  # proc-allow: standalone host copy (issue #797)
        [sys.executable, str(script), "--profile", name, "--root", str(clone)],
        capture_output=True, text=True, timeout=180,
    )
    text = (proc.stdout or proc.stderr or "").strip().splitlines()
    tail = text[-1] if text else f"exit {proc.returncode}"
    if proc.returncode == 0:
        return f"SYNC-OK {name} {tail}"
    if proc.returncode in (3, 4):
        return f"SYNC-REFUSED {name} {tail}"
    return f"SYNC-FAIL {name} rc={proc.returncode} {tail}"


def install_from_clone(clone: Path) -> str:
    source = clone / "scripts" / "fleet_sync_tick.py"
    if not source.is_file():
        return "SCRIPT-NOT-ON-MAIN"
    data = source.read_bytes()
    changed = []
    for dest in host_copies():
        if dest.is_file() and dest.read_bytes() == data:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        dest.chmod(0o755)
        changed.append(str(dest))
    if not changed:
        return "SCRIPT-CURRENT"
    return "SCRIPT-SYNCED " + " ".join(changed)


def run(repo: Path, clone: Path, profiles: Path, *, do_profiles: bool, do_script: bool) -> int:
    clone_action, clone_extra = refresh(clone, clone_if_missing=True)
    print(f"CLONE-{clone_action.upper()} {clone_extra}")
    repo_action, repo_extra = refresh(repo, clone_if_missing=False)
    print(f"WORKTREE-{repo_action.upper()} {repo_extra}")
    if do_profiles and clone_action in ("current", "ff"):
        names = profile_names(clone, profiles)
        if not names:
            print("SYNC-NONE")
        for name in names:
            print(sync_profile(clone, name))
    elif do_profiles:
        print("SYNC-SKIPPED clone not current")
    if do_script and clone_action in ("current", "ff"):
        print(install_from_clone(clone))
    # A held worktree is a report, not a failed tick. A clone that could not refresh is.
    return 0 if clone_action in ("current", "ff") else 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, default=REPO_DEFAULT)
    p.add_argument("--clone", type=Path, default=CLONE_DEFAULT)
    p.add_argument("--profiles", type=Path, default=PROFILES_DEFAULT)
    p.add_argument("--no-profiles", action="store_true")
    p.add_argument("--no-script-sync", action="store_true")
    args = p.parse_args(argv)
    return run(args.repo, args.clone, args.profiles, do_profiles=not args.no_profiles, do_script=not args.no_script_sync)


if __name__ == "__main__":
    sys.exit(main())
