"""agent_rule_sync copies AGENTS.md and refuses a soul that would drop a live line."""
from pathlib import Path

from scripts.agent_rule_sync import apply, drops_lines, plan


def _tree(root: Path) -> None:
    (root / "agents").mkdir(parents=True)
    (root / "AGENTS.md").write_text("rules\n")
    (root / "agents" / "manifest.json").write_text(
        '{"profiles": [{"name": "llgenie-planner"}, {"name": "other"}]}'
    )
    soul = root / "agents" / "llgenie-planner"
    soul.mkdir()
    (soul / "SOUL.md").write_text("alpha\nbeta\n")


def test_a_missing_agents_file_is_planned_and_written(tmp_path: Path):
    root = tmp_path / "repo"
    dest = tmp_path / "profiles"
    _tree(root)
    (dest / "llgenie-planner").mkdir(parents=True)
    (dest / "llgenie-planner" / "SOUL.md").write_text("alpha\nbeta\n")
    verdicts = plan(root, dest)
    assert "AGENTS-MISSING llgenie-planner" in verdicts
    assert "SOUL-SAME llgenie-planner" in verdicts
    wrote = apply(root, dest, verdicts)
    assert (dest / "llgenie-planner" / "AGENTS.md").read_text() == "rules\n"
    assert any(line.endswith("AGENTS.md") for line in wrote)
    assert plan(root, dest)[0] == "AGENTS-SAME llgenie-planner"


def test_a_soul_that_would_drop_a_live_line_is_refused(tmp_path: Path):
    root = tmp_path / "repo"
    dest = tmp_path / "profiles" / "llgenie-planner"
    _tree(root)
    dest.mkdir(parents=True)
    (dest / "AGENTS.md").write_text("rules\n")
    (dest / "SOUL.md").write_text("alpha\nbeta\nlive-only\n")
    assert drops_lines("alpha\nbeta\n", "alpha\nbeta\nlive-only\n")
    verdicts = plan(root, dest.parent)
    assert "SOUL-REFUSED llgenie-planner" in verdicts
    apply(root, dest.parent, verdicts)
    assert "live-only" in (dest / "SOUL.md").read_text()


def test_a_behind_soul_is_written(tmp_path: Path):
    root = tmp_path / "repo"
    dest = tmp_path / "profiles" / "llgenie-planner"
    _tree(root)
    dest.mkdir(parents=True)
    (dest / "SOUL.md").write_text("alpha\n")
    verdicts = plan(root, dest.parent)
    assert "SOUL-BEHIND llgenie-planner" in verdicts
    apply(root, dest.parent, verdicts)
    assert (dest / "SOUL.md").read_text() == "alpha\nbeta\n"
