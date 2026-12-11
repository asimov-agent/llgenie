#!/usr/bin/env python3
"""#3337: the verdict-gated write-back has a NARROW consumer, without weakening the gate.

The marker parse, the exact-head vehicle match and the check-run payload are driven here with
`gh`/`make` replaced by recording seams (the external systems are the stubs; the decision is the
product). The real `make check-pr-acceptance` is exercised separately at PR #3327's head with the
LIVE issue body — see the fixing PR's acceptance criteria.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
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
    make_call = next(c for c in calls if c[0][0] == "make")
    assert make_call[0] == ["make", "-s", "check-pr-acceptance"]
    assert make_call[1]["env"]["PR_BODY"] == str(body)
    assert make_call[1]["env"]["PR_NUMBER"] == "3327"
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


def _head_gh(rows):
    """Serve the pre-#3423 fixture's check-runs plus the workflow file each run belongs to."""
    def fake_gh(args, gh):
        if "check-runs" in args[1]:
            return rows
        match = re.search(r"/actions/runs/(\d+)", args[1])
        if match is not None and match.group(1) in ("111", "222", "999"):
            return {"name": "CI", "path": ".github/workflows/ci.yml"}
        raise AssertionError(f"unexpected gh call {args}")
    return fake_gh


def test_only_the_newest_red_gate_rows_are_selected(monkeypatch):
    monkeypatch.setattr(RW, "_gh", _head_gh(_head_rows(HEAD)))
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
    monkeypatch.setattr(RW, "_gh", _head_gh(rows))
    assert RW.failed_gate_runs(HEAD, "asimov-agent/llgenie") == []


def test_a_green_gate_rejudges_only_failed_jobs_then_dispatches_verdict(monkeypatch):
    # Given two stale red gate rows at the cited head and a re-run that completes
    seen = []

    def fake_gh(args, gh):
        if "check-runs" in args[1]:
            return _head_rows(HEAD)
        if "status:.status" in str(args[-1]):
            return {"status": "completed", "conclusion": "success"}
        return _head_gh(_head_rows(HEAD))(args, gh)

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


# --- #3423: group guard/scope by (name, workflow file), not name alone -------------------------

# The four gate rows MEASURED at PR #3414 head 2f4c8b799… (2026-11-30, check-runs API):
#   guard  failure 01:37:27Z run 46335595205  .github/workflows/ci.yml
#   guard  success 01:51:46Z run 46335595171  .github/workflows/holds.yml
#   guard  success 02:03:40Z run 46335595204  .github/workflows/scope.yml
#   scope  failure 02:17:35Z run 46335595204  .github/workflows/scope.yml
# plus an older red CI guard from a dead run, to pin the no-double-rerun rule.
MIXED_HEAD = "2f4c8b799000103ece19a7ad0a2301b3cf1a2fda"
CI_RUN = "46335595205"
HOLDS_RUN = "46335595171"
SCOPE_RUN = "46335595204"
STALE_RUN = "11111111111"
_RUN_PATHS = {CI_RUN: "ci.yml", HOLDS_RUN: "holds.yml",
              SCOPE_RUN: "scope.yml", STALE_RUN: "ci.yml"}


def _mixed_gate_rows():
    def row(name, conclusion, row_id, started, run):
        return {"name": name, "conclusion": conclusion, "id": row_id,
                "started_at": started, "completed_at": started,
                "details_url": (f"https://github.com/asimov-agent/llgenie/actions/"
                                f"runs/{run}/job/{row_id}")}
    return [
        row("scope", "failure", 141584421421, "2026-11-30T02:17:35Z", SCOPE_RUN),
        row("guard", "success", 141575918290, "2026-11-30T01:51:46Z", HOLDS_RUN),
        row("guard", "failure", 141575096404, "2026-11-30T01:37:27Z", CI_RUN),
        row("guard", "success", 141575096280, "2026-11-30T02:03:40Z", SCOPE_RUN),
        row("guard", "failure", 141000000001, "2026-11-30T01:00:00Z", STALE_RUN),
        row("linux / unit", "success", 141576347505, "2026-11-30T01:45:00Z", CI_RUN),
    ]


def _mixed_gh(rows):
    def fake_gh(args, gh):
        if "check-runs" in args[1]:
            return rows
        match = re.search(r"/actions/runs/(\d+)", args[1])
        if match is not None and match.group(1) in _RUN_PATHS:
            path = _RUN_PATHS[match.group(1)]
            return {"name": path.removesuffix(".yml"), "path": f".github/workflows/{path}"}
        raise AssertionError(f"unexpected gh call {args}")
    return fake_gh


def test_mixed_workflow_guard_rows_keep_the_red_ci_guard(monkeypatch):
    # Given the measured four-row head: a green guard from holds/scope is NEWER than the red CI
    #       guard, and an older red CI guard from a dead run is also present
    monkeypatch.setattr(RW, "_gh", _mixed_gh(_mixed_gate_rows()))
    # When  the write-back re-eval selects failed gate runs by (name, workflow file)
    selected = RW.failed_gate_runs(MIXED_HEAD, "asimov-agent/llgenie")
    # Then  the red CI guard and the genuinely red scope run are selected, not []
    assert selected == [SCOPE_RUN, CI_RUN], selected
    # And   a newer bot guard from another workflow cannot supersede the CI guard, while the
    #       strictly older red CI guard from the dead run is not re-run twice
    assert STALE_RUN not in selected and HOLDS_RUN not in selected


def test_mixed_workflow_rejudge_reruns_each_selected_run_once(monkeypatch):
    # Given the same mixed-workflow head and a green acceptance gate
    seen = []

    def fake_gh(args, gh):
        if "check-runs" in args[1]:
            return _mixed_gate_rows()
        match = re.search(r"/actions/runs/(\d+)", args[1])
        if "status:.status" in str(args[-1]):
            return {"status": "completed", "conclusion": "success"}
        if match is not None and match.group(1) in _RUN_PATHS:
            return {"name": "x", "path": f".github/workflows/{_RUN_PATHS[match.group(1)]}"}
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
    # When  the consumer re-judges
    got = RW.rejudge(MIXED_HEAD, "asimov-agent/llgenie", max_wait=1, poll=0)
    # Then  only the two governing red runs are re-run, each once, failed jobs only
    reruns = [c[3] for c in seen if c[:3] == ["gh", "run", "rerun"]]
    assert reruns == [SCOPE_RUN, CI_RUN], reruns
    assert all("--failed" in c for c in seen if c[:3] == ["gh", "run", "rerun"])
    assert got["reruns"] == [SCOPE_RUN, CI_RUN] and STALE_RUN not in reruns


def test_unresolvable_workflow_is_named_in_summary_and_never_rerun(monkeypatch, tmp_path):
    # Given a red guard row whose workflow file cannot be resolved (failed run read)
    ghost = "22222222222"
    rows = [{"name": "guard", "conclusion": "failure", "id": 55,
             "started_at": "2026-11-30T03:00:00Z", "completed_at": "2026-11-30T03:00:00Z",
             "details_url": (f"https://github.com/asimov-agent/llgenie/actions/"
                             f"runs/{ghost}/job/55")}]

    def fake_gh(args, gh):
        if "check-runs" in args[1]:
            return rows
        if ghost in args[1]:
            return {"name": "", "path": ""}
        raise AssertionError(f"unexpected gh call {args}")

    monkeypatch.setattr(RW, "_gh", fake_gh)
    monkeypatch.setattr(RW, "run", lambda cmd, **kw: (_ for _ in ()).throw(
        AssertionError(f"no rerun may be guessed: {cmd}")))
    # When  the re-eval reads that head
    assert RW.failed_gate_runs(MIXED_HEAD, "asimov-agent/llgenie") == []
    summary = tmp_path / "summary.md"
    got = RW.rejudge(MIXED_HEAD, "asimov-agent/llgenie", summary_file=str(summary))
    # Then  nothing is re-run, and the named reason is in the job summary
    assert got == {"reruns": [], "verdict": "none"}
    text = summary.read_text()
    assert "guard row 55" in text
    assert "workflow file unresolvable" in text and "not re-running on a guess" in text


GATE = ROOT / "scripts" / "check_pr_acceptance.py"


def _git(repo: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "gate test",
           "GIT_AUTHOR_EMAIL": "gate-test@example.com",
           "GIT_COMMITTER_NAME": "gate test",
           "GIT_COMMITTER_EMAIL": "gate-test@example.com"}
    r = subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True, env=env)
    if r.returncode:
        raise RuntimeError(r.stderr.strip())
    return (r.stdout or "").strip()


def _scratch_history(tmp_path: Path) -> tuple[str, str, str, Path]:
    """(base, head, sibling, repo): `head` descends from `base`, `sibling` forks at `base` — a real
    commit that is NOT an ancestor of `head`, the #3108 non-ancestor shape measured on commits."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "--initial-branch=main")
    (repo / "f.txt").write_text("base\n")
    _git(repo, "add", "f.txt")
    _git(repo, "commit", "-q", "-m", "base")
    base = _git(repo, "rev-parse", "HEAD")
    (repo / "g.txt").write_text("head\n")
    _git(repo, "add", "g.txt")
    _git(repo, "commit", "-q", "-m", "head commit")
    head = _git(repo, "rev-parse", "HEAD")
    _git(repo, "branch", "sibling", base)
    _git(repo, "checkout", "-q", "sibling")
    (repo / "h.txt").write_text("sibling\n")
    _git(repo, "add", "h.txt")
    _git(repo, "commit", "-q", "-m", "sibling commit")
    sibling = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", "main")
    return base, head, sibling, repo


def _fake_gh(tmp_path: Path, issue_body: str) -> str:
    """The gate's one external read (the LIVE linked issue) is served by a stub script; the gate's
    own decision logic runs unchanged — the service is stubbed, never the product (#796)."""
    gh = tmp_path / "gh"
    gh.write_text("#!/usr/bin/env python3\nimport json\nprint(json.dumps("
                  f"{{\"body\": {issue_body!r}, \"state\": \"open\"}}))\n")
    gh.chmod(0o755)
    return str(gh)


def _gate_via_make(cmd: list[str], *, cwd, env: dict) -> subprocess.CompletedProcess:
    """The seam's `make -s check-pr-acceptance` boundary, executed with the exact flags the make
    target passes (mk/gates.mk:163) against scripts/check_pr_acceptance.py itself.

    The consumer's head-fetch half (#3472) shells `git` through the same seam: in these tests that
    git is REAL and runs against the scratch repo, so the squash range is measured on commits
    rather than mocked.
    """
    if cmd[0] == "git":
        return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)
    assert cmd[:2] == ["make", "-s"], f"the seam must call the gate through make: {cmd}"
    return subprocess.run(
        [sys.executable, str(GATE), "check",
         "--body-file", env["PR_BODY"],
         "--base", env["PR_BASE"], "--rev", env["PR_HEAD"],
         "--gh", env["GH_STUB"], "--cwd", env["GATE_CWD"]],
        cwd=str(cwd), capture_output=True, text=True)


ISSUE_UNTICKED = "## Acceptance criteria\n" \
                 "- [x] 1 the seam exists (proven: make lint rc=0 @HEAD)\n" \
                 "- [ ] 2 nobody ran it at this head\n"
ISSUE_SHA_PROVENANCE = "## Acceptance criteria\n" \
                       "- [x] 1 the seam exists (proven: make lint rc=0 @HEAD)\n" \
                       "- [x] 2 measured before the rebase (proven: make lint rc=0 @SIBLING)\n"
ISSUE_PROVEN = "## Acceptance criteria\n" \
               "- [x] 1 the seam exists (proven: make lint rc=0 @HEAD)\n" \
               "- [x] 2 measured here (proven: make lint rc=0 @HEAD)\n"
#: A proof bound to a patch-id the head does not carry: the change it measured is not the change
#: at the head, so it is still a red (#6586/#6677).
ISSUE_PATCH_STALE = "## Acceptance criteria\n" \
                    "- [x] 1 the seam exists (proven: make lint rc=0 at patch 000000000000)\n"


def test_a_matched_write_back_runs_the_unchanged_gate_at_the_cited_head(monkeypatch, tmp_path):
    # Given  a scratch history so the ancestor rule is measured on commits, and a stub gh that
    #        answers only for the linked issue #3321
    base, head, sibling, repo = _scratch_history(tmp_path)

    def run_write_back(issue_body: str, out: Path):
        pr_body = tmp_path / f"pr-{len(issue_body)}.md"
        pr_body.write_text("closes #3321\n\n" + issue_body)
        monkeypatch.setattr(RW, "run", lambda cmd, cwd=None, env=None, **kw:
                            _gate_via_make(cmd, cwd=cwd,
                                          env={**(env or {}),
                                               "GH_STUB": _fake_gh(tmp_path, issue_body),
                                               "GATE_CWD": str(repo)}))
        return RW.verdict(3321, 3327, head, "asimov-agent/llgenie", str(pr_body),
                          base, repo, str(out), run_id="46333867831")

    # When   the write-back re-evaluates an issue that still has an unticked box
    red = run_write_back(ISSUE_UNTICKED.replace("@HEAD", head), tmp_path / "unticked.json")
    # Then   the UNCHANGED gate is what reddens it, and the unticked item is named
    assert red["conclusion"] == "failure", red["output"]["text"]
    assert "nobody ran it at this head" in red["output"]["text"]

    # When   every box is ticked and one proof names a head a rebase rewrote
    provenance = run_write_back(ISSUE_SHA_PROVENANCE.replace("@HEAD", head).replace("@SIBLING", sibling),
                                tmp_path / "provenance.json")
    # Then   the gate is GREEN: a commit sha in a proof is historical provenance, never a stale
    #        head — a lane is not reddened for being rebased (#6677)
    assert provenance["conclusion"] == "success", provenance["output"]["text"]

    # When   a proof is bound to a patch-id the head does not carry
    red = run_write_back(ISSUE_PATCH_STALE, tmp_path / "patch-stale.json")
    # Then   the patch-id currency check is the thing that reddens it, and the binding is named
    assert red["conclusion"] == "failure", red["output"]["text"]
    assert "patch-id" in red["output"]["text"]

    # When   every box is ticked with a proof at the cited head
    green = run_write_back(ISSUE_PROVEN.replace("@HEAD", head), tmp_path / "green.json")
    # And    only then is the write-back a SUCCESS — the seam never forces a green (#3422 AC4)
    assert green["conclusion"] == "success", green["output"]["text"]
    assert head in green["output"]["text"]
def _origin_and_checkout(tmp_path: Path) -> tuple[Path, str, str, str]:
    """(checkout, base, head, sibling): a `main` checkout cloned WITHOUT the cited head commit, the
    head reachable only through the `refs/pull/<pr>/head` ref, and a real non-ancestor sibling.

    This is the #3472 shape: the re-eval job checks out `main`, an OPEN PR's head is not on main,
    so `git merge-base origin/main <head>` cannot resolve the squash range.
    """
    origin = tmp_path / "origin"
    origin.mkdir()
    _git(origin, "init", "-q", "--initial-branch=main")
    (origin / "f.txt").write_text("base\n")
    _git(origin, "add", "f.txt")
    _git(origin, "commit", "-q", "-m", "base commit closes #3321")
    base = _git(origin, "rev-parse", "HEAD")
    (origin / "g.txt").write_text("head\n")
    _git(origin, "add", "g.txt")
    _git(origin, "commit", "-q", "-m", "the open PR head commit")
    head = _git(origin, "rev-parse", "HEAD")
    _git(origin, "branch", "sibling", base)
    _git(origin, "checkout", "-q", "sibling")
    (origin / "h.txt").write_text("sibling\n")
    _git(origin, "add", "h.txt")
    _git(origin, "commit", "-q", "-m", "sibling commit")
    sibling = _git(origin, "rev-parse", "HEAD")
    _git(origin, "checkout", "-q", "main")
    _git(origin, "update-ref", "refs/pull/3327/head", head)
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    _git(checkout, "init", "-q", "--initial-branch=main")
    (checkout / "m.txt").write_text("main tip\n")
    _git(checkout, "add", "m.txt")
    _git(checkout, "commit", "-q", "-m", "main tip")
    subprocess.run(["git", "remote", "add", "origin", str(origin)], cwd=str(checkout),
                   check=True, capture_output=True, text=True)
    return checkout, base, head, sibling


def _run_git_or_gate(cmd: list[str], *, cwd=None, env=None, **kw):
    """git is real (the fetch and the squash range ARE git), the gate's `make` seam is the stub."""
    if cmd[0] == "git":
        return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)
    merged = {**(env or {})}
    if kw.get("GH_STUB"):
        merged["GH_STUB"] = kw["GH_STUB"]
    if kw.get("GATE_CWD"):
        merged["GATE_CWD"] = kw["GATE_CWD"]
    return _gate_via_make(cmd, cwd=cwd, env=merged)


def test_an_open_pr_head_is_fetched_before_the_gate_reads_the_squash_range(monkeypatch, tmp_path):
    # Given  a `main` checkout that does not contain the cited OPEN PR head
    checkout, base, head, sibling = _origin_and_checkout(tmp_path)
    assert RW._head_readable(checkout, head) is False

    # When   the consumer resolves the squash base for that head
    effective = RW._effective_base(checkout, head, base, 3327)
    # Then   the PR ref was fetched and the squash half stays measured at the real base
    assert effective == base
    assert RW._head_readable(checkout, head) is True

    # And    when the head cannot be fetched at all, only the squash half is dropped — never a
    #        squash-range red over a head whose boxes are proven (#3472)
    absent = "0" * 40
    missing = RW._effective_base(checkout, absent, base, 9999)
    assert missing == ""


def test_the_gate_itself_still_reds_on_an_unreadable_squash_range(tmp_path):
    # Given  the UNCHANGED gate and a base whose range cannot be resolved against the rev
    checkout, base, _head, _sibling = _origin_and_checkout(tmp_path)
    body = tmp_path / "pr-body.md"
    body.write_text("closes #3321")
    issue = tmp_path / "issue.md"
    issue.write_text("## Acceptance criteria\n- [x] done (proven: make lint rc=0 " + base + ")\n")
    gh = _fake_gh(tmp_path, issue.read_text())
    # When   it is run with the unreadable base and an absent rev
    p = subprocess.run([sys.executable, str(GATE), "check", "--body-file", str(body),
                        "--base", base, "--rev", "deadbeefdeadbeefdeadbeefdeadbeefdeadbeefdeadbeef",
                        "--gh", gh, "--cwd", str(checkout)],
                       capture_output=True, text=True)
    # Then   the gate is red on the squash range: the fix is in the consumer, not in the gate
    assert p.returncode != 0
    assert "squash range" in (p.stdout + p.stderr)


def test_a_write_back_at_a_head_the_checkout_lacks_verdicts_on_the_boxes(monkeypatch, tmp_path):
    # Given  the checkout without the head, and a stub gh serving the linked issue
    checkout, base, head, sibling = _origin_and_checkout(tmp_path)
    monkeypatch.setattr(RW, "run", lambda cmd, cwd=None, env=None, **kw:
                        _run_git_or_gate(cmd, cwd=cwd, env=env, GH_STUB=_fake_gh(tmp_path, ""),
                                        GATE_CWD=str(checkout)))

    def verdict_for(issue_body: str, pr: int | None) -> dict:
        gh = _fake_gh(tmp_path, issue_body)
        monkeypatch.setattr(RW, "run", lambda cmd, cwd=None, env=None, **kw:
                            _run_git_or_gate(cmd, cwd=cwd, env=env, GH_STUB=gh,
                                           GATE_CWD=str(checkout)))
        pr_body = tmp_path / f"pr-body-{len(issue_body)}.md"
        pr_body.write_text("closes #3321\n\n" + issue_body)
        return RW.verdict(3321, pr, head, "asimov-agent/llgenie", str(pr_body),
                          base, checkout, str(tmp_path / f"out-{len(issue_body)}.json"),
                          run_id="46393084030")

    # When   every criterion is ticked with a proof at the cited head
    green = verdict_for(ISSUE_PROVEN.replace("@HEAD", head), 3327)
    # Then   the re-eval is SUCCESS, not the squash-range red the checkout produced (#3472)
    assert green["conclusion"] == "success", green["output"]["text"]
    assert "squash-range" not in green["output"]["text"]

    # And    an unticked box is still RED even with the squash half skipped
    red = verdict_for(ISSUE_UNTICKED.replace("@HEAD", head), 3327)
    assert red["conclusion"] == "failure", red["output"]["text"]

    # And    a proof bound to a patch-id the head does not carry is still RED (#3108/#6677)
    stale = verdict_for(ISSUE_PATCH_STALE, 3327)
    assert stale["conclusion"] == "failure", stale["output"]["text"]


def test_the_reeval_workflow_fetches_the_cited_head():
    # The workflow must carry the fetch itself, not rely on a checkout of main containing it.
    text = (ROOT / ".github/workflows/acceptance-writeback-reeval.yml").read_text()
    assert 'git fetch --no-tags origin "pull/${PR}/head"' in text
    assert "issue #3472" in text
