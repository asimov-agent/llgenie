"""A concluded red pipeline is per-PR work, not one collapsed tracker."""

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PROMPT = (
    REPO / "agents" / "llgenie-planner" / "prompts" / "llgenie-orchestrator-tick.md"
)
CONTRACT = (
    REPO
    / "agents"
    / "llgenie-planner"
    / "skills"
    / "llgenie-bot-orchestration"
    / "references"
    / "orchestrator-tick-contract.md"
)


def test_the_tick_dispatches_each_concluded_red_pipeline():
    text = PROMPT.read_text(encoding="utf-8")
    assert "check-pr-acceptance-body" in text
    assert "QUEUED or IN_PROGRESS is not a failure" in text
    assert "kanban.max_in_progress_per_profile" in text
    assert "under 10" in text
    assert "does not tick a box" in text
    assert "ci-scope published no scope" in text
    assert "already has one card" in text


def test_the_tick_contract_matches_the_per_pr_rule():
    text = CONTRACT.read_text(encoding="utf-8")
    assert "check-pr-acceptance-body" in text
    assert "A lane under 10" in text
    assert "does not tick a box" in text
    assert "NO DECISION" in text
