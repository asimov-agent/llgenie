"""Hermetic tests for the per-PR red dispatcher. No network, no kanban."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_PATH = Path(__file__).resolve().parents[1] / "agents/llgenie-planner/bin/red_head_dispatch.py"
# Executing a shipped script writes __pycache__ beside it. The tree is what
# sync-agent-profile copies, so a .pyc left here lands in the live profile and
# the sync test then looks for a file the sync itself skipped.
_prior_dwb = sys.dont_write_bytecode
sys.dont_write_bytecode = True
_SPEC = importlib.util.spec_from_file_location("red_head_dispatch", _PATH)
mod = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(mod)
sys.dont_write_bytecode = _prior_dwb


def test_body_is_not_classified_as_acceptance():
    step = (
        "make check-pr-acceptance-body (a PR whose OWN acceptance checklist is the SOLE vehicle"
    )
    assert mod.match_step(step) == "check-pr-acceptance-body"
    assert mod.match_step("make check-pr-acceptance (issue boxes") == "check-pr-acceptance"
    assert mod.match_step("make check-pr-commit-checkboxes (body 3 commit 0") == "check-pr-commit-checkboxes"
    assert mod.match_step("make check-pr-closing (a claimed issue") == "check-pr-closing"
    assert mod.match_step("make ci-unit (test-unit)") is None


def test_same_step_name_is_one_row_per_pull_request():
    rows = [
        {"number": 3408, "sha": "fcb57c4a18ab", "steps": [("check-pr-acceptance-body", "make check-pr-acceptance-body")]},
        {"number": 3378, "sha": "a22fd4940000", "steps": [("check-pr-acceptance-body", "make check-pr-acceptance-body")]},
    ]
    actions = mod.plan(rows)
    assert len(actions) == 2
    assert {row["number"] for row in actions} == {3408, 3378}
    assert {row["assignee"] for row in actions} == {"llgenie-pr-reviever"}
    assert len({id(row) for row in actions}) == 2


def test_two_checks_on_one_pull_request_are_two_cards():
    rows = [{
        "number": 3416,
        "sha": "3af23116dd00",
        "steps": [
            ("check-pr-closing", "make check-pr-closing"),
            ("check-pr-acceptance", "make check-pr-acceptance"),
        ],
    }]
    actions = mod.plan(rows)
    assert [row["check"] for row in actions] == ["check-pr-closing", "check-pr-acceptance"]
    assert actions[0]["assignee"] == "llgenie-ci-pipelines-maintainer"
    assert actions[1]["assignee"] == "llgenie-pr-reviever"


def test_unit_failure_is_not_a_per_pr_card():
    assert mod.plan([{"number": 3390, "sha": "abc", "steps": []}]) == []
    assert mod.checks_from_steps(["make ci-unit (AssertionError roster)"]) == []


def test_stale_merged_completes_only_when_every_named_pr_is_merged():
    cards = [
        {"id": "t_merged", "status": "running", "title": "unblocks PR #3345"},
        {"id": "t_mixed", "status": "running", "title": "unblocks PR #3345 and PR #3408"},
        {"id": "t_plain", "status": "running", "title": "Fix #3378 red gates"},
        {"id": "t_done", "status": "done", "title": "unblocks PR #3345"},
    ]
    done = mod.stale_merged(cards, {3345})
    assert [card["id"] for card in done] == ["t_merged"]
    assert mod.stale_merged(cards, {3345, 3408})[0]["id"] == "t_merged"
    both = [card["id"] for card in mod.stale_merged(cards, {3345, 3408})]
    assert "t_mixed" in both
    assert "t_plain" not in both


def test_done_card_does_not_block_a_retry_key():
    cards = [{
        "id": "t_old",
        "status": "done",
        "title": "red-head PR #3378 check-pr-acceptance-body",
    }]
    decision, key = mod.hold_decision(cards, 3378, "a22fd4940000aaaa", "check-pr-acceptance-body")
    assert decision == "create"
    assert key == "red-head-3378-a22fd4940000-check-pr-acceptance-body-r1"


def test_live_red_head_card_skips():
    cards = [{
        "id": "t_live",
        "status": "ready",
        "title": "red-head PR #3408 check-pr-acceptance-body",
    }]
    decision, key = mod.hold_decision(cards, 3408, "fcb57c4a18ab", "check-pr-acceptance-body")
    assert decision == "skip"
    assert key == "t_live"
    # the body card must not occupy the shorter acceptance check
    other, _ = mod.hold_decision(cards, 3408, "fcb57c4a18ab", "check-pr-acceptance")
    assert other == "create"


def test_in_flight_run_is_not_a_concluded_red():
    runs = [
        {"workflowName": "pipeline", "status": "in_progress", "conclusion": "", "createdAt": "2026-11-30T02:00:00Z"},
        {"workflowName": "pipeline", "status": "completed", "conclusion": "failure", "createdAt": "2026-11-30T01:00:00Z", "databaseId": 1},
    ]
    assert mod.red_runs(runs) == []
    concluded = [{
        "workflowName": "pipeline",
        "status": "completed",
        "conclusion": "failure",
        "createdAt": "2026-11-30T02:00:00Z",
        "databaseId": 9,
    }]
    assert mod.red_runs(concluded)[0]["databaseId"] == 9


def test_prompts_name_the_dispatcher():
    root = Path(__file__).resolve().parents[1]
    tick = (root / "agents/llgenie-planner/prompts/llgenie-orchestrator-tick.md").read_text()
    rebase = (root / "agents/llgenie-planner/prompts/llgenie-auto-rebase-resolve.md").read_text()
    needle = 'python3 "$HOME/.hermes/profiles/llgenie-planner/bin/red_head_dispatch.py" --apply'
    assert needle in tick
    assert needle in rebase
