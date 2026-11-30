"""The planner skill dispatches each concluded red, and does not collapse the board."""

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKILL = (
    REPO
    / "agents"
    / "llgenie-planner"
    / "skills"
    / "llgenie-bot-orchestration"
    / "SKILL.md"
)
TRIAGE = (
    REPO
    / "agents"
    / "llgenie-planner"
    / "skills"
    / "llgenie-bot-orchestration"
    / "references"
    / "red-signal-triage.md"
)


def test_the_skill_dispatches_each_concluded_red():
    text = SKILL.read_text(encoding="utf-8")
    assert "One running card does not finish the lane." in text
    assert "check-pr-acceptance-body" in text
    assert "does not tick a box" in text
    assert "Same step name on thirty pull requests is thirty cards" in text
    assert "ci-scope` published no scope decision" in text
    assert "0 running tasks onto a specific red PR" not in text
    assert "read one log before briefing a single lane" not in text


def test_the_triage_keeps_acceptance_reds_per_pull_request():
    text = TRIAGE.read_text(encoding="utf-8")
    assert "Each unticked acceptance box is that pull request's write-back." in text
    assert "is per-PR, not that collapse" in text
    assert "Do not call the class owned because one card is already running." in text
    assert "kanban.max_in_progress_per_profile" in text
    assert "ci-scope` published no scope decision" in text
