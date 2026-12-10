"""Issue #6563: a lane may not commit the scratch its own tools write."""
from __future__ import annotations

import subprocess
from pathlib import Path

from scripts import check_lane_scope as cls


def fixture_repo(tmp_path: Path) -> Path:
    git = lambda *a: subprocess.run(["git"] + list(a), cwd=tmp_path, capture_output=True, text=True, check=True)
    git("init", "-q", "-b", "main")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.com")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "real_gate.py").write_text("print('the change the lane came for')\n")
    git("add", "-A")
    git("commit", "-q", "-m", "base")
    return tmp_path


def base_sha(tmp_path: Path) -> str:
    return subprocess.run(["git", "rev-parse", "HEAD~1"], cwd=tmp_path, capture_output=True, text=True).stdout.strip()


def commit_lane(tmp_path: Path, message: str) -> None:
    git = lambda *a: subprocess.run(["git"] + list(a), cwd=tmp_path, capture_output=True, text=True, check=True)
    git("add", "-A")
    git("commit", "-q", "-m", message)


def test_a_lane_that_adds_only_its_own_change_passes(tmp_path):
    repo = fixture_repo(tmp_path)
    (repo / "scripts" / "real_gate.py").write_text("print('now with the fix')\n")
    commit_lane(repo, "feat: the actual change")
    cls.REPO = repo
    assert cls.check(base_sha(repo)) == 0
    assert cls.report(base_sha(repo)) == 0


def test_committed_review_records_are_a_finding(tmp_path):
    repo = fixture_repo(tmp_path)
    (repo / ".review-records").mkdir()
    (repo / ".review-records" / "pr3083-evidence.md").write_text("evidence\n")
    commit_lane(repo, "chore: sweep noise")
    cls.REPO = repo
    finding = cls.findings(cls.added_paths(base_sha(repo)))
    assert len(finding) == 1
    assert ".review-records/pr3083-evidence.md" in finding[0]
    assert cls.check(base_sha(repo)) == 1


def test_a_committed_runtime_cache_is_a_finding(tmp_path):
    repo = fixture_repo(tmp_path)
    (repo / "cache" / "acceptwave").mkdir(parents=True)
    (repo / "cache" / "acceptwave" / "posted.json").write_text('{"3178": "ok"}')
    commit_lane(repo, "chore: sweep noise")
    cls.REPO = repo
    assert cls.check(base_sha(repo)) == 1
    assert "cache/acceptwave/posted.json" in cls.findings(cls.added_paths(base_sha(repo)))[0]


def test_a_script_at_the_repository_root_is_a_finding(tmp_path):
    repo = fixture_repo(tmp_path)
    (repo / "measure_claims.py").write_text("print('hand-written helper')\n")
    commit_lane(repo, "chore: sweep noise")
    cls.REPO = repo
    assert cls.check(base_sha(repo)) == 1
    assert "measure_claims.py" in cls.findings(cls.added_paths(base_sha(repo)))[0]


def test_a_nested_script_is_not_a_root_level_finding(tmp_path):
    repo = fixture_repo(tmp_path)
    (repo / "scripts" / "measure_claims.py").write_text("print('in the right place')\n")
    commit_lane(repo, "feat: the actual change")
    cls.REPO = repo
    assert cls.check(base_sha(repo)) == 0


def test_the_report_never_fails_even_when_the_check_does(tmp_path):
    repo = fixture_repo(tmp_path)
    (repo / "cache").mkdir()
    (repo / "cache" / "bodies.json").write_text("{}")
    commit_lane(repo, "chore: sweep noise")
    cls.REPO = repo
    assert cls.check(base_sha(repo)) == 1
    assert cls.report(base_sha(repo)) == 0


def test_the_gitignore_covers_the_scratch_a_sweep_writes():
    text = (Path(__file__).resolve().parent.parent / ".gitignore").read_text()
    assert ".review-records/" in text
    assert "cache/acceptwave/" in text
