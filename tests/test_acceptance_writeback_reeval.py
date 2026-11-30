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


def test_review_verdict_marker_is_eligible(monkeypatch, tmp_path):
    # Given  the real review-shaped write-back the reviewer emits (issue #3359: `review=<id>`
    #        and the measured 40-hex head in one (proven:) suffix)
    marker = (f"(proven: llgenie-pr-reviever review=6105410459 head={HEAD} "
              f"pytest tests/test_check_pr_acceptance.py rc=0 {HEAD})")
    assert RW.parse_writeback(marker) == (6105410459, HEAD)
    # And   a prose-only proven suffix is still NOT a write-back
    assert RW.parse_writeback(f"(proven: measured at {HEAD})") is None
    body = tmp_path / "issue.md"
    body.write_text("## Acceptance criteria\n- [x] 1 " + marker + "\n")
    monkeypatch.setattr(RW, "_gh", lambda args, gh: _rows())
    # When  that issues.edited event is probed
    got = RW.probe_for_issue(str(body), 3321, "asimov-agent/llgenie")
    # Then  the same vehicle is selected and the verdict id is named in the reason
    assert got["eligible"] is True and got["pr"] == 3327 and got["head"] == HEAD
    assert "verdict=6105410459" in got["reason"]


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
    assert "make acceptance-writeback-reeval-rejudge" in text
    assert 'gh api -X POST "repos/$REPO/check-runs" --input "$CHECKS_FILE"' in text
    assert "actions: write" in text  # re-run + dispatch are Actions writes, not a full fan-out
    assert "- run: make check-pr-acceptance" not in text
    for banned in ("git push", "git rebase", "gh pr merge", "schedule:"):
        assert banned not in text, banned


def _head_rows(head: str, run: str = "111"):
    base = f"https://github.com/asimov-agent/llgenie/actions/runs/{run}"
    return [
        {"name": "guard", "conclusion": "failure", "details_url": base + "/job/1",
         "id": 20, "started_at": "2026-11-29T22:00:00Z"},
        {"name": "scope", "conclusion": "failure", "details_url": base + "/job/2",
         "id": 21, "started_at": "2026-11-29T22:00:00Z"},
        # A strictly older red of the same job name cannot re-drive another run.
        {"name": "guard", "conclusion": "failure",
         "details_url": "https://github.com/asimov-agent/llgenie/actions/runs/999/job/3",
         "id": 10, "started_at": "2026-11-29T21:00:00Z"},
        # A green matrix leg and a row with no run id are never re-run.
        {"name": "linux / unit", "conclusion": "success", "details_url": base + "/job/4",
         "id": 22, "started_at": "2026-11-29T22:01:00Z"},
        {"name": "scope", "conclusion": "failure", "details_url": "", "id": 23,
         "started_at": "2026-11-29T22:02:00Z"},
    ]


def test_only_the_newest_red_gate_rows_are_selected(monkeypatch):
    monkeypatch.setattr(RW, "_gh", lambda args, gh: _head_rows(HEAD))
    assert RW.failed_gate_runs(HEAD, "asimov-agent/llgenie") == ["111"]


def test_a_newer_green_gate_row_means_no_rerun(monkeypatch):
    # A newer green row has already superseded the stale red; re-running the old run is wasteful.
    rows = _head_rows(HEAD)
    rows.append({"name": "guard", "conclusion": "success",
                 "details_url": "https://github.com/asimov-agent/llgenie/actions/runs/222/job/9",
                 "id": 30, "started_at": "2026-11-29T22:30:00Z"})
    rows.append({"name": "scope", "conclusion": "success",
                 "details_url": "https://github.com/asimov-agent/llgenie/actions/runs/222/job/10",
                 "id": 31, "started_at": "2026-11-29T22:30:00Z"})
    monkeypatch.setattr(RW, "_gh", lambda args, gh: rows)
    assert RW.failed_gate_runs(HEAD, "asimov-agent/llgenie") == []


def test_a_green_gate_rejudges_only_failed_jobs_then_dispatches_verdict(monkeypatch):
    # Given two stale red gate rows at the cited head and a re-run that completes
    seen = []

    def fake_gh(args, gh):
        if "check-runs" in args[1]:
            return _head_rows(HEAD)
        if "/actions/runs/111" in args[1]:
            return {"status": "completed", "conclusion": "success"}
        raise AssertionError(f"unexpected gh call {args}")

    class Result:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(cmd, **kw):
        seen.append(cmd)
        return Result()

    monkeypatch.setattr(RW, "_gh", fake_gh)
    monkeypatch.setattr(RW, "run", fake_run)
    monkeypatch.setattr(RW.time, "sleep", lambda _s: None)
    # When the gate is genuinely green and the consumer re-judges
    got = RW.rejudge(HEAD, "asimov-agent/llgenie", max_wait=1, poll=0)
    # Then it re-runs ONLY the failed jobs of that run at the unchanged head, never a full re-run,
    #     and asks ci-verdict to re-judge that same run+sha.
    assert got == {"reruns": ["111"], "verdict": "dispatched"}
    assert ["gh", "run", "rerun", "111", "--failed", "--repo",
            "asimov-agent/llgenie"] in seen
    assert ["gh", "workflow", "run", "ci-verdict.yml", "--repo",
            "asimov-agent/llgenie", "-f", "run_id=111", "-f", f"head_sha={HEAD}"] in seen
    assert not any(c[:4] == ["gh", "run", "rerun"] and "--failed" not in c for c in seen)
    assert not any("999" in c for c in seen)


def test_red_gate_never_rejudges_and_diagnostic_row_cannot_supersede_the_gate(monkeypatch, tmp_path):
    # A red gate is a ticket, not a re-judge trigger: the workflow's step guard is explicit.
    text = (ROOT / ".github" / "workflows" / "acceptance-writeback-reeval.yml").read_text()
    assert "steps.verdict.outputs.conclusion == 'success'" in text
    # The posted row has its OWN name, so head_check_rows can never mistake it for `guard`/`scope`.
    assert RW.CHECK_NAME not in ("guard", "scope")
    body = tmp_path / "pr-body.md"
    body.write_text("closes #3321")
    out = tmp_path / "check-run.json"
    monkeypatch.setattr(RW, "run", lambda cmd, **kw: type("P", (), {
        "returncode": 1, "stdout": "[check-pr-acceptance] 1 violation(s)\n  item 1 still `- [ ]`",
        "stderr": ""})())
    payload = RW.verdict(3321, 3327, HEAD, "asimov-agent/llgenie", str(body),
                         "origin/main", ROOT, str(out))
    assert payload["conclusion"] == "failure" and "item 1" in payload["output"]["text"]
    assert payload["name"] == RW.CHECK_NAME
