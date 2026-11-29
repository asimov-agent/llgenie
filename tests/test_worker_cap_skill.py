"""The planner skill must not park the fleet on a stale cap of 5."""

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
REVIVAL = (
    REPO
    / "agents"
    / "llgenie-planner"
    / "skills"
    / "llgenie-bot-orchestration"
    / "references"
    / "kanban-board-revival.md"
)


def test_the_planner_skill_allows_ten_workers_per_lane():
    text = SKILL.read_text(encoding="utf-8")
    assert "kanban.max_in_progress_per_profile: 10" in text
    assert "kanban.max_in_progress: 130" in text
    assert "13 lanes × 10" in text
    assert "hermes kanban dispatch" in text
    assert "5 observed" not in text
    assert "dispatch --max" not in text


def test_the_board_revival_reference_matches_the_lane_cap():
    text = REVIVAL.read_text(encoding="utf-8")
    assert "kanban.max_in_progress_per_profile: 10" in text
    assert "kanban.max_in_progress: 130" in text
    assert "hermes kanban dispatch" in text
    assert "5 observed" not in text
    assert "dispatch --max" not in text
