#!/usr/bin/env python3
"""Keep the fleet worktree and the llgenie profiles current with the repo (host tick).

The canonical copy is this file in asimov-agent/llgenie. `make fleet-sync-tick-install`
copies it byte-identically onto ~/.hermes/scripts/fleet_sync_tick.py, and the planner
cron `llgenie-fleet-sync-tick` runs that copy with --no-agent. Each run then:

1. Fast-forwards the clean monitor clone (~/.hermes/checkouts/llgenie-main) to origin/main.
2. Fast-forwards ~/repository/git/llgenie when it is behind and has no tracked edits.
   Untracked files do not block that. A tracked edit, a diverged checkout, or an
   untracked path the incoming tree would overwrite is named and left untouched.
3. Syncs every llgenie-* profile that exists both in the clone's agents/ tree and under
   ~/.hermes/profiles by calling scripts/agent_profile_sync.py with no --force. A
   truncated tree or a live file newer than the tree is refused by that script and
   reported, not overwritten.
4. Copies this script onto the host paths from the refreshed clone when the file is
   on that tree. Until it is, copies the blob the canonical remote's branch carries
   — the remote whose URL is `asimov-agent/llgenie`, whatever the clone names it —
   so the host runs the repo file. A dirty working-tree edit is never the source.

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
def upstream() -> str:
    """Clone URL. Read at call time so a runner test can point it at a local repo."""
    return os.environ.get("LLGENIE_MONITOR_UPSTREAM", "https://github.com/asimov-agent/llgenie.git")
SCRIPT_REL = "scripts/fleet_sync_tick.py"


def script_branch() -> str:
    """Branch that carries this file until origin/main has it."""
    return os.environ.get("LLGENIE_FLEET_SYNC_BRANCH", "ci/fleet-sync-tick")


def host_copies() -> list[Path]:
    home = Path.home()
    return [
        home / ".hermes" / "scripts" / "fleet_sync_tick.py",
        home / ".hermes" / "profiles" / "llgenie-planner" / "scripts" / "fleet_sync_tick.py",
    ]


def git(cwd: Path | None, *args: str, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    cmd = ["git", *(("-C", str(cwd)) if cwd else ()), *args]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)  # proc-allow: standalone host copy; scripts/proc.py is not importable at the installed path (issue #797)


def git_bytes(cwd: Path | None, *args: str, timeout: int = 120) -> subprocess.CompletedProcess[bytes]:
    cmd = ["git", *(("-C", str(cwd)) if cwd else ()), *args]
    return subprocess.run(cmd, capture_output=True, timeout=timeout)  # proc-allow: standalone host copy; scripts/proc.py is not importable at the installed path (issue #797)


def detail(proc: subprocess.CompletedProcess[str]) -> str:
    return (proc.stderr or proc.stdout or "").strip().splitlines()[0] if (proc.stderr or proc.stdout) else f"git exit {proc.returncode}"


def plan(dirty: bool, head: str, main: str, ancestor: bool) -> str:
    """What to do with a checkout. Never 'ff' tracked edits or a diverged tree.

    `dirty` means a tracked path is modified. Untracked files alone are not dirty.
    """
    if dirty:
        return "held"
    if head == main:
        return "current"
    if ancestor:
        return "ff"
    return "diverged"


def _tracked_dirty(path: Path) -> bool:
    """True when a tracked path is changed. Lines starting with ?? are untracked."""
    for line in git(path, "status", "--porcelain").stdout.splitlines():
        if line and not line.startswith("??"):
            return True
    return False


def _sha(path: Path, rev: str) -> str:
    return git(path, "rev-parse", rev).stdout.strip()


def _ancestor(path: Path, older: str, newer: str) -> bool:
    return git(path, "merge-base", "--is-ancestor", older, newer).returncode == 0


def canonical_remote(path: Path) -> str:
    """Remote that fetches asimov-agent/llgenie. A fork named origin is not it.

    `$HOME/repository/git/llgenie` calls that remote origin. The other clone,
    `$HOME/repository/git/ai-repositories/llgenie`, calls it upstream and calls
    the fork origin. Fetching origin there moves the checkout to the fork.
    """
    chosen = "origin"
    for line in git(path, "remote", "-v").stdout.splitlines():
        parts = line.split()
        if len(parts) < 2 or "(fetch)" not in line:
            continue
        name, url = parts[0], parts[1]
        if "asimov-agent/llgenie" in url:
            if name == "origin":
                return "origin"
            chosen = name
    return chosen


def refresh(path: Path, *, clone_if_missing: bool) -> tuple[str, str]:
    """Return (action, extra). action is current|ff|held|diverged|fail."""
    if not (path / ".git").exists():
        if not clone_if_missing:
            return "fail", f"missing {path}"
        path.parent.mkdir(parents=True, exist_ok=True)
        cloned = git(None, "clone", upstream(), str(path), timeout=600)
        if cloned.returncode != 0:
            return "fail", detail(cloned)
    remote = canonical_remote(path)
    tip = f"{remote}/main"
    fetched = git(path, "fetch", remote, "main")
    if fetched.returncode != 0:
        return "fail", f"fetch: {detail(fetched)}"
    head, main = _sha(path, "HEAD"), _sha(path, tip)
    action = plan(_tracked_dirty(path), head, main, _ancestor(path, "HEAD", tip))
    if action == "ff":
        merged = git(path, "merge", "--ff-only", tip)
        if merged.returncode != 0:
            text = f"{merged.stderr or ''}\n{merged.stdout or ''}"
            if "would be overwritten by merge" in text:
                behind = git(path, "rev-list", "--count", f"HEAD..{tip}").stdout.strip() or "?"
                return "held", f"untracked would be overwritten behind={behind}"
            return "fail", f"ff-only: {detail(merged)}"
        return "ff", f"{head[:12]}..{main[:12]}"
    if action == "held":
        behind = git(path, "rev-list", "--count", f"HEAD..{tip}").stdout.strip() or "?"
        return "held", f"dirty behind={behind}"
    if action == "diverged":
        return "diverged", f"head={head[:12]} {tip}={main[:12]}"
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


def _blob(repo: Path, rev: str) -> bytes | None:
    proc = git_bytes(repo, "show", f"{rev}:{SCRIPT_REL}")
    if proc.returncode != 0:
        return None
    return proc.stdout


def _script_dirty(repo: Path) -> bool:
    return bool(git(repo, "status", "--porcelain", "--", SCRIPT_REL).stdout.strip())


def script_bytes(repo: Path, clone: Path) -> tuple[bytes | None, str]:
    """Bytes the host should run, and the label of the source.

    The refreshed clone wins once origin/main has the file. Until then the
    open branch blob wins over a local checkout, and a dirty working-tree
    edit of the script is never the source.
    """
    clone_path = clone / SCRIPT_REL
    if clone_path.is_file():
        return clone_path.read_bytes(), "clone"
    branch = script_branch()
    if branch:
        remote = canonical_remote(clone)
        fetched = git(clone, "fetch", remote, branch)
        if fetched.returncode == 0:
            ref = f"{remote}/{branch}"
            blob = _blob(clone, ref)
            if blob is not None:
                return blob, ref
    if (repo / ".git").exists() and not _script_dirty(repo):
        blob = _blob(repo, "HEAD")
        if blob is not None:
            return blob, "repo"
    return None, "missing"


def install_script(repo: Path, clone: Path, dests: list[Path] | None = None) -> str:
    data, label = script_bytes(repo, clone)
    if data is None:
        return "SCRIPT-NOT-ON-MAIN"
    changed = []
    for dest in host_copies() if dests is None else dests:
        if dest.is_file() and dest.read_bytes() == data:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        dest.chmod(0o755)
        changed.append(str(dest))
    if not changed:
        return f"SCRIPT-CURRENT {label}"
    return f"SCRIPT-SYNCED {label} " + " ".join(changed)


def host_extra_checkouts() -> list[Path]:
    """Main worktree of the clone whose origin is the fork, when it is present."""
    path = Path.home() / "repository" / "git" / "ai-repositories" / "llgenie-main"
    return [path] if (path / ".git").exists() else []


def run(repo: Path, clone: Path, profiles: Path, *, do_profiles: bool, do_script: bool,
        extra: list[Path] | None = None) -> int:
    clone_action, clone_extra = refresh(clone, clone_if_missing=True)
    print(f"CLONE-{clone_action.upper()} {clone_extra}")
    repo_action, repo_extra = refresh(repo, clone_if_missing=False)
    print(f"WORKTREE-{repo_action.upper()} {repo_extra}")
    for path in extra or []:
        action, info = refresh(path, clone_if_missing=False)
        print(f"EXTRA-{action.upper()} {path} {info}")
    if do_profiles and clone_action in ("current", "ff"):
        names = profile_names(clone, profiles)
        if not names:
            print("SYNC-NONE")
        for name in names:
            print(sync_profile(clone, name))
    elif do_profiles:
        print("SYNC-SKIPPED clone not current")
    if do_script and clone_action in ("current", "ff"):
        print(install_script(repo, clone))
    # A held worktree is a report, not a failed tick. A clone that could not refresh is.
    return 0 if clone_action in ("current", "ff") else 1


def seed_profiles(clone: Path, profiles: Path) -> None:
    """Create an empty destination for every llgenie profile the checkout carries.

    `profile_names` only syncs a profile whose live directory already exists.
    A runner has no ~/.hermes home, so the destinations live under the runner
    base and start empty. An empty destination cannot shrink a live file.
    """
    agents = clone / "agents"
    if not agents.is_dir():
        return
    for path in sorted(agents.iterdir()):
        if path.is_dir() and path.name.startswith("llgenie-"):
            (profiles / path.name).mkdir(parents=True, exist_ok=True)


def runner(checkout: Path, base: Path) -> int:
    """The host tick's sync, on a runner, without replacing the host cron script.

    Fast-forwards `checkout` when it is clean and behind `origin/main`, fast-forwards
    a fleet clone under `base` (cloned from the upstream when missing), and syncs
    each llgenie profile from the checkout with no `--force`. `do_script` stays false:
    the host cron is what copies `scripts/fleet_sync_tick.py` onto ~/.hermes.
    """
    fleet = base / "fleet"
    profiles = base / "profiles"
    if not (fleet / ".git").exists():
        base.mkdir(parents=True, exist_ok=True)
        cloned = git(None, "clone", upstream(), str(fleet), timeout=600)
        if cloned.returncode != 0:
            print(f"WORKTREE-FAIL {detail(cloned)}")
            return 1
    seed_profiles(checkout, profiles)
    return run(fleet, checkout, profiles, do_profiles=True, do_script=False)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, default=REPO_DEFAULT)
    p.add_argument("--clone", type=Path, default=CLONE_DEFAULT)
    p.add_argument("--profiles", type=Path, default=PROFILES_DEFAULT)
    p.add_argument("--no-profiles", action="store_true")
    p.add_argument("--no-script-sync", action="store_true")
    p.add_argument("--runner", action="store_true",
                   help="sync this checkout and a runner-local fleet clone; do not replace the host cron script")
    p.add_argument("--runner-base", type=Path, default=None)
    args = p.parse_args(argv)
    if args.runner:
        base = args.runner_base or Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "llgenie-fleet-sync"
        return runner(Path.cwd(), base)
    return run(args.repo, args.clone, args.profiles, do_profiles=not args.no_profiles,
               do_script=not args.no_script_sync, extra=host_extra_checkouts())


if __name__ == "__main__":
    sys.exit(main())
