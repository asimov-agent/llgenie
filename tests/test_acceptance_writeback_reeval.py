#!/usr/bin/env python3
"""#3337: the verdict-gated write-back has a NARROW consumer, without weakening the gate.

The marker parse, the exact-head vehicle match and the check-run payload are driven here with
`gh`/`make` replaced by recording seams (the external systems are the stubs; the decision is the
product). The real `make check-pr-acceptance` is exercised separately at PR #3327's head with the
LIVE issue body — see the fixing PR's acceptance criteria.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# One import root for the suite (issue #796): tests/conftest.py puts scripts/ on sys.path,
# so a new test imports the module through the package and adds no new bare/bootstrap root.
from scripts import acceptance_writeback_reeval as RW

HEAD = "baafc0ec51d609c36f73d92b687c67fa49cdca7d"
OTHER = "75f103ce18e42830d0a98f3be33b68436235eded"
MARKER = (f"(proven: llgenie-pr-reviever/comment=7258094957/head={HEAD}/"
          "command rc=0 baafc0ec51d609c36f73d92b687c67fa49cdca7d …)")
BODY = "## Acceptance criteria\n- [x] 1 " + MARKER + "\n- [x] 2\n"


def _rows(head: str = HEAD):
    return [{"number": 3327, "headRefOid": head, "body": "closes #3321\n\nReal PR body."},
            {"number": 3324, "headRefOid": OTHER, "body": "closes #3324 only"}]


def test_marker_shape_is_required(monkeypatch):
    # Given an incidental body that merely mentions a sha (no comment id, no proven marker)
    assert RW.parse_writeback(f"head={HEAD}\n") is None
    assert RW.parse_writeback("(proven: comment=1/head=deadbeef)") is None
    # When  the verdict-gated writer's exact shape is present
    got = RW.parse_writeback(BODY)
    # Then  its comment id and 40-hex head are the probe's inputs
    assert got == (7258094957, HEAD)


def test_probe_finds_the_open_pr_at_the_exact_head(monkeypatch, tmp_path):
    # Given  a write-back marker at HEAD and exactly one OPEN PR closing the edited issue at HEAD
    body = tmp_path / "issue.md"
    body.write_text(BODY)
    monkeypatch.setattr(RW, "_gh", lambda args, gh: _rows())
    # When   the issues.edited event is probed
    got = RW.probe_for_issue(str(body), 3321, "asimov-agent/llgenie")
    # Then   the PR and head are named; an unmarked edit would drive nothing
    assert got["eligible"] is True and got["pr"] == 3327 and got["head"] == HEAD
    body.write_text("just an incidental description edit\n")
    assert RW.probe_for_issue(str(body), 3321, "asimov-agent/llgenie")["eligible"] is False


def test_probe_accepts_the_rest_pull_shape(monkeypatch, tmp_path):
    # GitHub's REST `/pulls` puts the head sha under `head.sha`, NOT `headRefOid` (measured live).
    body = tmp_path / "issue.md"
    body.write_text(BODY)
    monkeypatch.setattr(RW, "_gh", lambda args, gh: [
        {"number": 3327, "head": {"sha": HEAD}, "body": "closes #3321"}])
    got = RW.probe_for_issue(str(body), 3321, "asimov-agent/llgenie")
    assert got["eligible"] is True and got["pr"] == 3327 and got["head"] == HEAD


def test_a_non_ancestor_head_stays_red(monkeypatch, tmp_path):
    # Given  a marker citing a head that is NOT any open PR's head at the issue
    body = tmp_path / "issue.md"
    body.write_text(BODY.replace(HEAD, OTHER))
    monkeypatch.setattr(RW, "_gh", lambda args, gh: _rows())
    got = RW.probe_for_issue(str(body), 3321, "asimov-agent/llgenie")
    assert got["eligible"] is True and got["pr"] is None
    # When   the verdict is built for that unmatched head
    out = tmp_path / "check-run.json"
    monkeypatch.setattr(RW, "run", lambda cmd, **kw: type("P", (), {
        "returncode": 0, "stdout": "", "stderr": ""})())
    payload = RW.verdict(3321, got["pr"], OTHER, "asimov-agent/llgenie", str(body),
                         "origin/main", ROOT, str(out))
    # Then   it is RED and names #2288/#3108; never a green for a non-ancestor
    assert payload["conclusion"] == "failure"
    assert "#2288/#3108" in payload["output"]["text"]
    assert json.loads(out.read_text())["head_sha"] == OTHER


def test_gate_rc_decides_the_verdict_and_the_item_is_named(monkeypatch, tmp_path):
    # Given  the real gate returning rc=1 naming an unticked item at that head
    class Result:
        def __init__(self, rc, text):
            self.returncode, self.stdout, self.stderr = rc, text, ""

    calls = []

    def fake_run(cmd, **kw):
        calls.append((cmd, kw))
        return Result(1, "[check-pr-acceptance] 1 violation(s)\n  item 4 still `- [ ]`\n")

    monkeypatch.setattr(RW, "run", fake_run)
    body = tmp_path / "pr-body.md"
    body.write_text("closes #3321")
    out = tmp_path / "check-run.json"
    # When   the narrow re-evaluation builds its payload
    red = RW.verdict(3321, 3327, HEAD, "asimov-agent/llgenie", str(body),
                     "origin/main", ROOT, str(out), run_id="46274987669")
    # Then   the check-run is RED, names the item and passes the LIVE body + exact head to the gate
    assert red["conclusion"] == "failure" and "item 4" in red["output"]["text"]
    assert red["head_sha"] == HEAD and "PR_HEAD=" + HEAD in red["output"]["text"]
    assert calls[0][0] == ["make", "-s", "check-pr-acceptance"]
    assert calls[0][1]["env"]["PR_BODY"] == str(body)
    assert calls[0][1]["env"]["PR_NUMBER"] == "3327"
    # And    a green gate rc=0 is a SUCCESS — the consumer never forces a verdict
    monkeypatch.setattr(RW, "run", lambda cmd, **kw: Result(0, "[check-pr-acceptance] OK"))
    green = RW.verdict(3321, 3327, HEAD, "asimov-agent/llgenie", str(body),
                       "origin/main", ROOT, str(out))
    assert green["conclusion"] == "success" and "check-pr-acceptance] OK" in green["output"]["text"]


def test_enforce_events_and_security_scan_are_untouched():
    # The narrow consumer must not widen the reactor's trigger surface or weaken the scan gate.
    policy = json.loads((ROOT / "data" / "security-policy.json").read_text())
    assert policy["enforce_events"] == ["schedule", "workflow_dispatch"]
    gates = (ROOT / "mk" / "security.mk").read_text()
    assert "check-security-scan:" in gates and "scripts/security_scan.py check" in gates


def test_workflow_is_narrow_and_uses_the_manual_check_run_path():
    text = (ROOT / ".github" / "workflows" / "acceptance-writeback-reeval.yml").read_text()
    assert "types: [edited]" in text and "pull_request:" not in text and "schedule:" not in text
    assert "make acceptance-writeback-reeval-probe" in text
    assert "make acceptance-writeback-reeval-verdict" in text
    assert 'gh api -X POST "repos/$REPO/check-runs" --input "$CHECKS_FILE"' in text
    assert "- run: make check-pr-acceptance" not in text
    for banned in ("git push", "git rebase", "gh pr merge", "schedule:"):
        assert banned not in text, banned
