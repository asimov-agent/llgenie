#!/usr/bin/env python3
"""The #3146 race, reproduced against a real git remote (no mock of the guard).

PR #3145 merged at 20:51:02Z; the implementer pushed `ba8b795d` onto the dead head branch at
20:53:15Z and the post-hoc orphan guard red'd main (run 46188533150, job 141114656824). These
tests drive the REAL `.githooks/pre-push` + REAL `scripts/push_target_guard.py` against a local
bare remote: only GitHub's API answer is a stub, via the documented `--gh`/`LLGENIE_GH` seam.

The positive controls matter as much as the refusal: OPEN and no-PR branches must still push,
otherwise the "fix" is just a broken pusher, and a guard that was never run on the old shape
has proved nothing.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


REPO = Path(__file__).resolve().parent.parent
HOOK_DIR = REPO / ".githooks"
GUARD = REPO / "scripts" / "push_target_guard.py"
BRANCH = "agent/issue-3087-verification-only"
BASE = "5b87d80ef0409b5460e4b8442ea2ef12e8cb352a"
LATE = "ba8b795dfd8358007f8d122ab18278fc48581fab"

from scripts import push_target_guard as guard  # noqa: E402


def _pr(number: int, state: str, when: str | None) -> dict:
    return {
        "number": number,
        "state": state,
        "merged_at": when,
        "closed_at": when,
        "head": {"ref": BRANCH, "sha": BASE},
    }


MERGED = [_pr(3145, "closed", "2026-11-28T20:51:02Z")]
OPEN = [_pr(3145, "open", None)]
NONE: list[dict] = []


def _fake_gh(tmp_path: Path, name: str, rows: list[dict], rc: int = 0) -> Path:
    log = tmp_path / f"{name}.log"
    gh = tmp_path / name
    payload = json.dumps(rows)
    gh.write_text(
        f"#!{sys.executable}\n"
        "import json, sys\n"
        f"with open({str(log)!r}, 'a') as fh:\n"
        "    fh.write(json.dumps(sys.argv[1:]) + '\\n')\n"
        f"sys.stdout.write({payload!r})\n"
        f"raise SystemExit({rc})\n"
    )
    gh.chmod(0o755)
    return gh


def _git(*args: str, cwd: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=cwd, env=env,
                          capture_output=True, text=True)


def _clone_with_late_commit(tmp_path: Path, name: str) -> tuple[Path, Path, str, str]:
    bare = tmp_path / f"{name}.git"
    work = tmp_path / name
    assert _git("init", "--bare", "-q", str(bare), cwd=tmp_path).returncode == 0
    assert _git("clone", "-q", str(bare), str(work), cwd=tmp_path).returncode == 0
    assert _git("config", "user.name", "Asimov Agent", cwd=work).returncode == 0
    assert _git("config", "user.email", "support@docondee.com", cwd=work).returncode == 0
    (work / "models.md").write_text("verified\n")
    assert _git("add", "models.md", cwd=work).returncode == 0
    assert _git("commit", "-qm", "verification record", cwd=work).returncode == 0
    assert _git("push", "-q", "origin", f"HEAD:refs/heads/{BRANCH}", cwd=work).returncode == 0
    base_sha = _git("rev-parse", "HEAD", cwd=work).stdout.strip()
    (work / "models.md").write_text("verified\nlate proof\n")
    assert _git("commit", "-qam", "mirror five acceptance proofs", cwd=work).returncode == 0
    late_sha = _git("rev-parse", "HEAD", cwd=work).stdout.strip()
    # Install the REAL repository hook; no copy, no reimplementation.
    assert _git("config", "core.hooksPath", str(HOOK_DIR), cwd=work).returncode == 0
    return bare, work, base_sha, late_sha


def _push(work: Path, gh: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.update({
        "LLGENIE_PUSH_GUARD": str(GUARD),
        "LLGENIE_GH": str(gh),
        "LLGENIE_REPO": "asimov-agent/llgenie",
    })
    return _git("push", "origin", f"HEAD:refs/heads/{BRANCH}", cwd=work, env=env)


def _remote_tip(bare: Path) -> str:
    out = _git("ls-remote", str(bare), f"refs/heads/{BRANCH}", cwd=bare.parent)
    assert out.returncode == 0
    return out.stdout.split()[0] if out.stdout.strip() else ""


def test_merged_pr_is_a_refusal_with_the_dead_vehicle_named():
    d = guard.classify(MERGED, BRANCH)
    assert d["verdict"] == "merged"
    msg = guard.refusal(d)
    assert BRANCH in msg and "merged PR #3145" in msg and BASE in msg
    assert "cut a NEW branch" in msg


def test_open_and_no_pr_are_allowed():
    assert guard.classify(OPEN, BRANCH)["verdict"] == "open"
    assert guard.classify(NONE, BRANCH)["verdict"] == "allow"


def test_merged_head_plus_late_push_is_refused_and_no_orphan_reaches_remote(tmp_path):
    """The exact #3146 shape: merged head + late commit -> rc!=0, remote tip unchanged."""
    bare, work, base_sha, late_sha = _clone_with_late_commit(tmp_path, "merged")
    assert _remote_tip(bare) == base_sha and late_sha != base_sha
    gh = _fake_gh(tmp_path, "gh-merged", MERGED)
    proc = _push(work, gh)
    assert proc.returncode != 0
    assert "merged PR #3145" in proc.stderr and BRANCH in proc.stderr
    assert _remote_tip(bare) == base_sha, "the late commit must never reach the remote"
    calls = [json.loads(line) for line in (tmp_path / "gh-merged.log").read_text().splitlines()]
    assert any("state=all" in " ".join(c) and BRANCH in " ".join(c) for c in calls)


def test_open_pr_and_no_pr_controls_still_push(tmp_path):
    """A guard that refuses everything is not a fix; both live shapes must still move."""
    for name, rows in (("open", OPEN), ("none", NONE)):
        (tmp_path / name).mkdir()
        bare, work, _base, late_sha = _clone_with_late_commit(tmp_path / name, "work")
        gh = _fake_gh(tmp_path / name, "gh", rows)
        proc = _push(work, gh)
        assert proc.returncode == 0, proc.stderr
        assert _remote_tip(bare) == late_sha


def test_without_the_guard_the_same_late_push_recreates_the_orphan(tmp_path):
    """Negative control: the old shape (no hook) accepted exactly this push.

    The fix is only a fix if removing it restores the defect; this test is the
    "run the rule against the old tree" proof, not a claim about the new one.
    """
    bare, work, _base, late_sha = _clone_with_late_commit(tmp_path, "old-shape")
    assert _git("config", "--unset", "core.hooksPath", cwd=work).returncode == 0
    gh = _fake_gh(tmp_path, "gh-old-shape", MERGED)  # the old tree never asks
    proc = _push(work, gh)
    assert proc.returncode == 0, proc.stderr
    assert _remote_tip(bare) == late_sha
    assert not (tmp_path / "gh-old-shape.log").exists()


def test_api_failure_closes_the_push_and_names_the_read_error(tmp_path):
    bare, work, base_sha, _late = _clone_with_late_commit(tmp_path, "failure")
    gh = _fake_gh(tmp_path, "gh-failure", NONE, rc=3)
    proc = _push(work, gh)
    assert proc.returncode != 0
    assert "cannot read live PR state" in proc.stderr
    assert _remote_tip(bare) == base_sha


def test_make_target_wraps_the_same_guard(tmp_path):
    """The hand-run entrypoint is the same decision, not a second implementation."""
    gh = _fake_gh(tmp_path, "gh-cli", MERGED)
    env = os.environ.copy()
    env["LLGENIE_GH"] = str(gh)
    # The make recipe passes its own gh (default `gh`), so drive the script CLI with the stub
    # exactly as the recipe does, plus the seam.
    proc = subprocess.run(
        [sys.executable, str(GUARD), "--branch", BRANCH, "--repo", "asimov-agent/llgenie",
         "--gh", str(gh)], capture_output=True, text=True, env=env)
    assert proc.returncode == 2
    assert "merged PR #3145" in proc.stderr
