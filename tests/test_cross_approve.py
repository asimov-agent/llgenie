"""The sweeper approves as the identity that did not open the pull request."""
from __future__ import annotations

import os
from pathlib import Path

from scripts import auto_merge as am

REPO = Path(__file__).resolve().parent.parent
PROMPT = REPO / "agents/llgenie-planner/prompts/llgenie-auto-approve-merge.md"
SCRIPT = REPO / "agents/llgenie-planner/bin/cross_approve_recheck.sh"
SKILL = REPO / "agents/llgenie-planner/skills/llgenie-cross-approve/SKILL.md"
BOTS = REPO / "mk/bots.mk"


def test_other_allowed_login_is_the_one_that_did_not_open():
    assert am.other_allowed_login("andyholst") == "asimov-agent"
    assert am.other_allowed_login("Asimov-Agent") == "andyholst"
    assert am.other_allowed_login("github-actions[bot]") == ""
    assert am.other_allowed_login("") == ""


def test_fill_cross_approver_sets_the_other_token_and_does_not_print_it(monkeypatch, capsys):
    monkeypatch.delenv("APPROVER_TOKEN", raising=False)

    def login(gh, token=""):
        return "asimov-agent" if token == "secret-token" else "andyholst"

    def fake_run(argv, capture_output, text):
        assert argv[-2:] == ["--user", "asimov-agent"]

        class R:
            returncode = 0
            stdout = "secret-token\n"
            stderr = ""

        return R()

    monkeypatch.setattr(am, "token_login", login)
    monkeypatch.setattr(am.subprocess, "run", fake_run)
    assert am.fill_cross_approver("gh") == ""
    assert os.environ["APPROVER_TOKEN"] == "secret-token"
    out = capsys.readouterr().out
    assert "secret-token" not in out
    assert "approved as `asimov-agent`" in out


def test_fill_cross_approver_leaves_a_preset_token(monkeypatch):
    monkeypatch.setenv("APPROVER_TOKEN", "already")
    called = []
    monkeypatch.setattr(am.subprocess, "run", lambda *a, **k: called.append(1))
    assert am.fill_cross_approver("gh") == ""
    assert called == []
    assert os.environ["APPROVER_TOKEN"] == "already"


def test_fill_cross_approver_refuses_a_token_that_is_the_same_account(monkeypatch, capsys):
    monkeypatch.delenv("APPROVER_TOKEN", raising=False)
    monkeypatch.setattr(am, "token_login", lambda gh, token="": "andyholst")

    class R:
        returncode = 0
        stdout = "same-token\n"
        stderr = ""

    monkeypatch.setattr(am.subprocess, "run", lambda *a, **k: R())
    reason = am.fill_cross_approver("gh")
    assert "self-approve" in reason
    assert "APPROVER_TOKEN" not in os.environ
    assert "same-token" not in capsys.readouterr().out


def test_recheck_calls_fill_only_when_cross_approve_is_set(monkeypatch):
    calls = []
    monkeypatch.setattr(am, "fill_cross_approver", lambda gh: calls.append(gh) or "")
    monkeypatch.setattr(am, "_gh", lambda *a, **k: "[]")
    monkeypatch.delenv("CROSS_APPROVE", raising=False)
    assert am.recheck("gh", "asimov-agent/llgenie", dry=True) == 0
    assert calls == []
    monkeypatch.setenv("CROSS_APPROVE", "1")
    assert am.recheck("gh", "asimov-agent/llgenie", dry=True) == 0
    assert calls == ["gh"]


def test_the_sweeper_prompt_script_and_skill_name_the_other_identity():
    prompt = PROMPT.read_text()
    script = SCRIPT.read_text()
    skill = SKILL.read_text()
    bots = BOTS.read_text()
    assert "opened by andyholst is approved as asimov-agent" in prompt
    assert "opened by asimov-agent is approved as andyholst" in prompt
    assert "cross_approve_recheck.sh" in prompt
    assert "CANNOT approve owner-authored" not in prompt
    assert "gh auth token --user" in script
    assert "echo \"$APPROVER_TOKEN\"" not in script
    assert "CROSS_APPROVE" in bots
    assert "CROSS=1" in bots
    assert "not green" in skill
    assert "asimov-agent" in skill and "andyholst" in skill
