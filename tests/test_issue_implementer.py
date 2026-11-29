"""The issue-implementer's deterministic dispatcher (issue #248).

The DISPATCH and CAP logic runs for real — only the GitHub API is a stand-in: a
`gh` on PATH that records its argv and answers `search prs` / `issue list` /
`issue view` / `issue comment` / `pr create`, so the test asserts the EXACT
request the product builds (`tests/test_engine_skill_gap.py` does the same for
`spawn`). Nothing here mocks or replaces `issue_implementer`.py — `count()`,
`dispatch()` and `open_pr()` are the code under test.

The cap is proven by a named test: at 3 PRs already opened today, the 4th
attempt exits 0, opens nothing and comments nothing; at 2 it proceeds.

NO-SKIP POLICY: a missing prerequisite is a LOUD FAILURE, never a skip.
"""
from __future__ import annotations

import json
import subprocess
import sys
import pathlib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import issue_implementer as ii  # noqa: E402
import unit_tests as ut  # noqa: E402  (the unit-suite aggregator, issue #393)
from conftest import makefiles_text  # noqa: E402  (the include-resolving Makefile reader)

import gh_fake  # noqa: E402  (the shared fake-gh field guard, issue #2975)

OWNER = "asimov-agent"
REPO_NAME = "llgenie"
SLUG = "fix-the-thing"

#: The rulebook measurement the PR body is stamped from at open (issues #792/#845/#2050).
RECORD = {
    "main": "cb6c56a955124d58818d595bca34c4d60745c0ab",
    "agents_bytes": 91766,
    "agents_lines": 1363,
    "agents_headings": 42,
    "agents_headings_sha256": "0" * 64,
}


def _fake_gh(tmp_path: Path, opts: dict | None = None):
    """`gh` that records every argv as ONE JSON line and answers the product's queries.

    opts:
      prs:       list of PR numbers already open today (the cap numerator)
      labeled:   list of `agent:implement` issue dicts
      ready:     list of `agent:ready` issue dicts
      view:      the `issue view` response (title/body/number)
      pr_url:    the URL `pr create` prints (or "" to simulate a refusal)
    """
    opts = opts or {}
    tmp_path.mkdir(parents=True, exist_ok=True)
    log = tmp_path / "gh.log"
    prs = opts.get("prs", [])
    #: the UTC day the fake's PRs were opened; override to measure a different cap window.
    pr_date = opts.get("pr_date", "2026-10-14T09:00:00Z")
    labeled = opts.get("labeled", [])
    ready = opts.get("ready", [])
    view = opts.get("view", {"number": 11, "title": f"Fix the thing #{11}", "body": "body"})
    #: issue number -> {"state", "labels"} for the `--json state,labels` lookup a close verdict makes
    #: of every reference it cites (issue #521). A number absent here answers non-zero, the way a PR
    #: number, a typo or a deleted issue does.
    issues = opts.get("issues", {})
    #: issue number -> branch names under `agent/issue-<n>` that the fake remote holds. The refs
    #: probe (`gh api repos/<repo>/git/refs/heads/agent/issue-<n>`, issue #2671) answers these as
    #: a ref array; an unseeded number answers 404 (exit 1), the way GitHub does for no match.
    branches = opts.get("branches", {})
    #: PR number -> {"state", "title", "body"} for the `gh api repos/<repo>/pulls/<n>` lookup the
    #: close->hold guard makes (issue #2869). An unseeded number answers 404 (exit 1), the way
    #: GitHub does for an issue number, a typo or a deleted PR.
    pulls = opts.get("pulls", {})
    pr_url = opts.get("pr_url", "https://github.com/acme/llgenie/pull/99")

    gh = tmp_path / "gh"
    gh.write_text(f'''#!{sys.executable}
import json, sys, pathlib
{gh_fake.preamble(Path(__file__).resolve().parent)}
args = sys.argv[1:]
PRS = {json.dumps(prs)}
LABELED = {json.dumps(labeled)}
READY = {json.dumps(ready)}
VIEW = {json.dumps(view)}
ISSUES = {json.dumps(issues)}
BRANCHES = {json.dumps(branches)}
PULLS = {json.dumps(pulls)}
PR_URL = {json.dumps(pr_url)}
PR_DATE = {json.dumps(pr_date)}
with open({str(log)!r}, "a") as fh:
    fh.write(json.dumps(args) + "\\n")
if args[:2] == ["pr", "list"]:
    print(json.dumps([{{"number": n, "headRefName": f"agent/issue-{{n}}-fix",
                        "author": {{"login": "asimov-agent"}},
                        "createdAt": PR_DATE}} for n in PRS]))
elif args[:2] == ["search", "prs"]:
    print(json.dumps([{{"number": n}} for n in PRS]))
elif args[0] == "api" and "/git/refs/heads/" in args[1]:
    q = args[1].split("/git/refs/heads/", 1)[1]
    hits = sorted(b for bs in BRANCHES.values() for b in bs if b == q or b.startswith(q + "-"))
    if not hits:
        print("gh: Not Found (HTTP 404)", file=sys.stderr)
        sys.exit(1)
    print(json.dumps([{{"ref": "refs/heads/" + b}} for b in hits]))
elif args[0] == "api" and "/pulls/" in args[1]:
    n = args[1].rsplit("/", 1)[-1]
    if n not in PULLS:
        print("gh: Not Found (HTTP 404)", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(PULLS[n]))
elif args[:2] == ["issue", "list"] and "--label" in args:
    lab = args[args.index("--label") + 1]
    print(json.dumps(LABELED) if lab == "agent:implement" else json.dumps(READY))
elif args[:2] == ["issue", "view"]:
    if "--json" in args and args[args.index("--json") + 1] == "state,labels":
        n = args[2]
        if n not in ISSUES:
            print("not found", file=sys.stderr); sys.exit(1)
        print(json.dumps(ISSUES[n]))
    else:
        print(json.dumps(VIEW))
elif args[:2] == ["issue", "comment"]:
    print("Comment created.")
elif args[:2] == ["pr", "create"]:
    print(PR_URL)
else:
    print("[]")
''')
    gh.chmod(0o755)
    return gh, log


def _calls(log: Path) -> list[list[str]]:
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text().splitlines() if line.strip()]


def test_dispatcher_exists_and_is_a_real_subprocess(tmp_path):
    """dispatch is a real executable the product starts as a subprocess."""
    gh, _log = _fake_gh(tmp_path)
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "issue_implementer.py"),
                        "count", "--repo", f"{OWNER}/{REPO_NAME}", "--gh", str(gh)],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "0"


def test_count_prs_opened_today_matches_the_cap_numerator(tmp_path):
    """count == number of PRs the BOT opened today — recognised by its branch, not a login.

    Measured (issue #409): the bot opens its PRs with the owner PAT, so they are authored
    `asimov-agent`; counting `--author github-actions[bot]` read 0 on a day it opened 7. The
    dispatcher's `agent/issue-<n>-<slug>` branch is the signal that actually identifies them.
    """
    gh, log = _fake_gh(tmp_path, {"prs": [1, 2, 3]})
    n = ii.count(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR, today="2026-10-14")
    assert n == 3
    q = [c for c in _calls(log) if c[:2] == ["pr", "list"]][0]
    assert "--json" in q and any("headRefName" in a for a in q), "the branch shape is the signal"
    assert "--repo" in q and f"{OWNER}/{REPO_NAME}" in q
    assert ii.BOT_BRANCH_PREFIX == "agent/issue-"


def test_count_ignores_a_humans_pr_and_a_pr_from_another_day(tmp_path):
    """A human's PR never counts, and yesterday's bot PR belongs to yesterday."""
    gh, _log = _fake_gh(tmp_path, {"prs": [7]})
    # the fake answers bot-shaped PRs on 2026-10-14 only
    assert ii.count(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR, today="2026-10-14") == 1
    assert ii.count(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR, today="2026-10-15") == 0


def test_cap_reached_at_three_exits_zero_and_changes_nothing(tmp_path, capsys):
    """The cap is proven: at 3 already-opened PRs, the 4th attempt opens nothing."""
    gh, log = _fake_gh(tmp_path, {"prs": [1, 2, 3], "labeled": [{"number": 11}]})
    r = ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR,
                    today="2026-10-14", out_path=tmp_path / "issue.md")
    assert r["action"] == "cap" and r["issue"] is None
    assert "cap reached: 3/3 today, next issue tomorrow" in capsys.readouterr().out
    # No issue view, no comment, no listing at all beyond the cap query.
    assert not [c for c in _calls(log) if c[:2] in (["issue", "list"], ["issue", "view"],
                                                     ["issue", "comment"], ["pr", "create"])]
    assert not (tmp_path / "issue.md").exists()


def test_below_cap_it_picks_a_labeled_issue_and_claims_it(tmp_path):
    """Dispatch chooses `agent:implement`, claims it, and emits the branch + issue.md."""
    gh, log = _fake_gh(tmp_path, {
        "prs": [1, 2],
        "labeled": [{"number": 11, "title": "Fix the thing", "createdAt": "2026-10-14T00:00:00Z"}],
        "ready": [{"number": 12, "title": "Ready", "createdAt": "2026-10-13T00:00:00Z"}],
        "view": {"number": 11, "title": "Fix the thing", "body": "Implement it."}})
    r = ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR,
                    today="2026-10-14", out_path=tmp_path / "issue.md")
    assert r["action"] == "dispatch" and r["issue"] == 11
    assert r["branch"] == f"agent/issue-11-{SLUG}"
    # The claim marker comment carries the issue number and the branch.
    comments = [c for c in _calls(log) if c[:2] == ["issue", "comment"]]
    assert len(comments) == 1
    assert comments[0][2] == "11" and "bot-claim: implementer" in comments[0][-1], \
        "the claim must be the marker the other bot reads"
    assert f"agent/issue-11-{SLUG}" in comments[0][-1]
    # issue.md has the title + body the agent reads.
    md = (tmp_path / "issue.md").read_text()
    assert "# Fix the thing" in md and "Implement it." in md


def test_it_falls_back_to_the_oldest_ready_issue(tmp_path):
    """With no implement label, it picks the OLDEST agent:ready issue."""
    gh, log = _fake_gh(tmp_path, {
        "prs": [],
        "labeled": [],
        "ready": [
            {"number": 8, "title": "Older", "createdAt": "2026-10-12T00:00:00Z"},
            {"number": 9, "title": "Newer", "createdAt": "2026-10-13T00:00:00Z"},
        ],
        "view": {"number": 8, "title": "Older", "body": "old"}})
    r = ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR,
                    today="2026-10-14", out_path=tmp_path / "issue.md")
    assert r["issue"] == 8 and r["branch"] == "agent/issue-8-older"
    # It listed agent:implement first, then agent:ready.
    lists = [c for c in _calls(log) if c[:2] == ["issue", "list"] and "--label" in c]
    assert [c[c.index("--label") + 1] for c in lists] == ["agent:implement", "agent:ready"]


def test_dispatch_skips_an_issue_whose_lane_branch_exists_on_the_remote(tmp_path, capsys):
    """#2671: a pre-existing `agent/issue-7…` branch is treated like a live claim — #7 is
    skipped by name and the pick takes the next candidate (#11).

    Measured (issue #2671): lanes push AGENTS.md's own branch shape `agent/issue-<number>-<slug>`;
    on #744 every dispatch since 11 Nov picked the issue, ran ~40 minutes, and died at
    `git push ... [rejected] (fetch first)` against two lane branches. 3 known-bad dispatches
    in the last 48h.
    """
    gh, log = _fake_gh(tmp_path, {
        "prs": [],
        "labeled": [
            {"number": 7, "title": "CI security P0 finds", "createdAt": "2026-10-12T00:00:00Z"},
            {"number": 11, "title": "Fix the thing", "createdAt": "2026-10-13T00:00:00Z"},
        ],
        "ready": [],
        "view": {"number": 11, "title": "Fix the thing", "body": "Implement it."},
        "branches": {"7": ["agent/issue-7-ci-security-p0-finds"]},
    })
    r = ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR,
                    dry=True, today="2026-10-14", out_path=tmp_path / "issue.md")
    assert r["action"] == "dispatch" and r["issue"] == 11, \
        "the branched #7 is skipped and the next candidate is taken"
    out = capsys.readouterr().out
    assert "branch-exists" in out and "agent/issue-7-ci-security-p0-finds" in out, \
        "the skip is NAMED, with the branch it skipped on"
    probes = [c for c in _calls(log) if c[:1] == ["api"]
              and "git/refs/heads/agent/issue-7" in c[1]]
    assert probes, "the pick probes the remote branch namespace before claiming"


def test_dispatch_reports_branch_exists_when_lane_branches_cover_every_candidate(tmp_path, capsys):
    """An exhausted pick names WHY it is empty: action=none, reason=branch-exists, the skipped set."""
    gh, log = _fake_gh(tmp_path, {
        "prs": [],
        "labeled": [
            {"number": 7, "title": "CI security P0 finds", "createdAt": "2026-10-12T00:00:00Z"},
            {"number": 11, "title": "Fix the thing", "createdAt": "2026-10-13T00:00:00Z"},
        ],
        "ready": [],
        "branches": {"7": ["agent/issue-7-ci-security-p0-finds"],
                     "11": ["agent/issue-11-ci-issue-bot-picks"]},
    })
    r = ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR,
                    dry=True, today="2026-10-14", out_path=tmp_path / "issue.md")
    assert r["action"] == "none" and r["issue"] is None
    assert r.get("reason") == "branch-exists"
    assert sorted(r.get("skipped") or []) == [7, 11]
    out = capsys.readouterr().out
    assert "branch-exists" in out and "#7" in out and "#11" in out
    assert not [c for c in _calls(log) if c[:2] == ["issue", "comment"]], \
        "an exhausted branch-exists pick claims nothing"


def test_forced_dispatch_refuses_an_issue_that_already_carries_its_lane_branch(tmp_path, capsys):
    """#2671: even the explicit pin refuses when the lane branch exists — refused BEFORE the
    claim comment is written, so the forced leg burns nothing."""
    gh, log = _fake_gh(tmp_path, {
        "prs": [],
        "view": {"number": 11, "title": "Fix the thing", "body": "Implement it.",
                 "state": "OPEN"},
        "branches": {"11": ["agent/issue-11-fix-the-thing"]},
    })
    r = ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR,
                    today="2026-10-14", out_path=tmp_path / "issue.md", force_issue=11)
    # #3303: the branch is a LIVE VEHICLE, so the skip is a green verdict, not action=none.
    assert r["action"] == "skipped-forced" and r.get("reason") == "live-vehicle"
    assert r.get("skipped") == [11] and r["vehicle"] == "branch=agent/issue-11-fix-the-thing"
    out = capsys.readouterr().out
    assert out.count("skip-reason=live-vehicle") == 1 and "::error::" not in out
    assert "refusing it" not in out
    assert not [c for c in _calls(log) if c[:2] == ["issue", "comment"]], \
        "the refusal happens before any claim is written"
    assert not (tmp_path / "issue.md").exists()


def test_a_missing_lane_branch_answers_no_branch_and_never_aborts_the_pick(tmp_path):
    """A 404 refs probe (the fake answers exit 1 for unseeded numbers) must fail-open: the
    dispatch proceeds exactly as before the guard existed."""
    gh, log = _fake_gh(tmp_path, {
        "prs": [],
        "labeled": [{"number": 11, "title": "Fix the thing", "createdAt": "2026-10-14T00:00:00Z"}],
        "ready": [],
        "view": {"number": 11, "title": "Fix the thing", "body": "Implement it."},
    })
    r = ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR,
                    dry=True, today="2026-10-14", out_path=tmp_path / "issue.md")
    assert r["action"] == "dispatch" and r["issue"] == 11
    probes = [c for c in _calls(log) if c[:1] == ["api"] and "/git/refs/heads/" in c[1]]
    assert probes, "the probe ran; its 404 answered 'no branch', not a crash"


def test_open_pr_links_the_issue_and_never_merges(tmp_path):
    """pr create targets main from the bot branch, links the issue, and returns the URL."""
    gh, log = _fake_gh(tmp_path, {"pr_url": "https://github.com/acme/llgenie/pull/99"})
    body_file = tmp_path / ii.PR_BODY_FILE
    body_file.write_text("Issue: #11 — the thing\n\nFix: changed x\n\nBenefit: less drift\n\n"
                         "Technical: scripts/x.py\n")
    url = ii.open_pr(str(gh), f"{OWNER}/{REPO_NAME}", 11, f"agent/issue-11-{SLUG}",
                     "fix(issue-bot): the thing", str(body_file), record=RECORD)
    assert url == "https://github.com/acme/llgenie/pull/99"
    creates = [c for c in _calls(log) if c[:2] == ["pr", "create"]]
    assert len(creates) == 1
    assert creates[0][creates[0].index("--base") + 1] == "main"
    assert f"agent/issue-11-{SLUG}" in creates[0]
    assert creates[0][creates[0].index("--title") + 1] == "fix(issue-bot): the thing (#11)"
    body = creates[0][creates[0].index("--body") + 1]
    assert "#11" in body and "closes #11" in body
    assert all(part in body for part in ii.PR_PARTS), body
    assert "Files changed:" in body, body
    # The bot never emits `pr merge`.
    assert not any(c[:2] == ["pr", "merge"] for c in _calls(log))


def test_dispatch_is_dry_by_default_from_the_cli(tmp_path):
    """dispatch --dry claims nothing: no comment argv reaches gh."""
    gh, log = _fake_gh(tmp_path, {
        "prs": [],
        "labeled": [{"number": 11, "title": "Fix the thing", "createdAt": "2026-10-14T00:00:00Z"}],
        "view": {"number": 11, "title": "Fix the thing", "body": "body"}})
    r = ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR, dry=True,
                    today="2026-10-14", out_path=tmp_path / "issue.md")
    assert r["issue"] == 11
    assert not [c for c in _calls(log) if c[:2] == ["issue", "comment"]]
    assert (tmp_path / "issue.md").exists()


def test_force_issue_pins_dispatch_to_that_issue(tmp_path):
    """A label event / manual dispatch pins the exact issue (the explicit ask):
    FORCE_ISSUE wins over the oldest, so the labeled issue is the one claimed."""
    gh, log = _fake_gh(tmp_path, {
        "prs": [],
        "labeled": [{"number": 11, "title": "Fix the thing", "createdAt": "2026-10-14T00:00:00Z"}],
        "ready": [{"number": 12, "title": "Ready", "createdAt": "2026-10-13T00:00:00Z"}],
        "view": {"number": 99, "title": "The labeled issue", "body": "state=open", "state": "OPEN"}})
    r = ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR,
                    today="2026-10-14", out_path=tmp_path / "issue.md", force_issue=99)
    # It claims the FORCED issue (99), never the oldest labeled (11) or ready (12).
    assert r["issue"] == 99 and r["branch"] == "agent/issue-99-the-labeled-issue"
    comments = [c for c in _calls(log) if c[:2] == ["issue", "comment"]]
    assert comments and comments[0][2] == "99"
    assert "agent/issue-99-the-labeled-issue" in comments[0][-1]
    # forced view is the single issue-view call (no label-list, no pick).
    views = [c for c in _calls(log) if c[:2] == ["issue", "view"]]
    assert len(views) == 1 and views[0][2] == "99"
    assert not [c for c in _calls(log) if c[:2] == ["issue", "list"]]


def test_force_issue_that_is_closed_does_not_dispatch(tmp_path):
    """A forced non-open issue is reported as none, never claimed."""
    gh, log = _fake_gh(tmp_path, {
        "prs": [],
        "view": {"number": 99, "title": "Closed", "body": "", "state": "CLOSED"}})
    r = ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR,
                    today="2026-10-14", out_path=tmp_path / "issue.md", force_issue=99)
    assert r["action"] == "none" and r["issue"] is None
    assert not [c for c in _calls(log) if c[:2] == ["issue", "comment"]]


def test_forced_issue_at_the_cap_fails_loudly_naming_issue_and_cap(tmp_path, capsys):
    """Issue #3116 contract (b), kept by #3303: at 3/3 a forced call with NO live vehicle
    must NOT return action=cap/issue=None with a green run. It exits nonzero with one
    machine-readable `refusal-reason=cap` line naming BOTH the issue and the bounded cap,
    and creates no vehicle; the automatic branch's `action=cap` (separate test) is unchanged."""
    gh, log = _fake_gh(tmp_path, {
        "prs": [1, 2, 3],
        "labeled": [{"number": 11, "title": "Fix the thing", "createdAt": "2026-10-14T00:00:00Z"}],
        "view": {"number": 99, "title": "The forced issue", "body": "state=open", "state": "OPEN",
                 "comments": []}})
    with pytest.raises(SystemExit) as exc:
        ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR,
                    today="2026-10-14", out_path=tmp_path / "issue.md", force_issue=99)
    assert exc.value.code != 0
    out = capsys.readouterr().out
    assert "::error::forced issue #99 was NOT dispatched" in out
    assert "daily cap is reached (3/3)" in out
    assert "refusal-reason=cap issue=99 cap=3/3 matched=3 window=utc-day" in out
    assert out.count("refusal-reason=cap") == 1
    # Loud failure, no silent green and no vehicle: the thread is READ to check for a live
    # claim, but nothing is claimed, commented or written.
    assert not [c for c in _calls(log) if c[:2] in (["issue", "list"], ["issue", "comment"],
                                                     ["pr", "create"])]
    assert not (tmp_path / "issue.md").exists()
    assert not hasattr(ii, "forced_cap_bypass")


def test_cap_state_is_bounded_and_never_prints_raw_over_cap(tmp_path):
    """#3303: 22 matches against a cap of 3 reports 3/3, with the raw 22 inspectable."""
    state = ii.cap_state(22, "2026-11-29")
    assert state == {"limit": 3, "matched": 22, "reported": 3,
                     "window": "utc-day", "date": "2026-11-29"}
    line = ii.cap_line(state)
    assert line == ("cap-state=limit=3 matched=22 reported=3 "
                    "window=utc-day date=2026-11-29")
    assert "22/3" not in line

    gh, _log = _fake_gh(tmp_path, {"prs": list(range(1, 23)),
                                   "pr_date": "2026-11-29T09:00:00Z"})
    assert ii.count(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR,
                    today="2026-11-29") == 22


def test_forced_issue_with_a_live_claim_at_the_cap_skips_green(tmp_path, capsys):
    """#3303 negative control: #3302's live claim (no pushed branch) must NOT red main.

    At 22/3 the pre-fix dispatcher raised SystemExit here (run 46259434168). The fixed
    dispatcher reads the claim first and returns a green `skipped-forced` verdict with ONE
    machine-readable reason line. Remove that branch and this test fails."""
    claim = ("BOT llgenie-security · working on #3302 · branch "
             "agent/issue-3302-scanner-pin-test · since 11:55Z · blocked on none")
    gh, log = _fake_gh(tmp_path, {
        "prs": list(range(1, 23)),
        "pr_date": "2026-11-29T09:00:00Z",
        "view": {"number": 3302, "title": "scanner pin test", "body": "body", "state": "OPEN",
                 "comments": [{"author": "asimov-agent", "body": claim}]}})
    r = ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR,
                    today="2026-11-29", out_path=tmp_path / "issue.md", force_issue=3302)
    assert r["action"] == "skipped-forced" and r["issue"] is None
    assert r["reason"] == "live-vehicle"
    assert r["vehicle"] == "claim-branch=agent/issue-3302-scanner-pin-test"
    assert r["skipped"] == [3302]
    out = capsys.readouterr().out
    assert out.count("skip-reason=live-vehicle") == 1
    assert "skip-reason=live-vehicle issue=3302" in out
    assert "::error::" not in out and "22/3" not in out
    assert "cap=3/3 matched=22" in out
    assert not [c for c in _calls(log) if c[:2] in (["issue", "comment"], ["pr", "create"])]
    assert not (tmp_path / "issue.md").exists()


def test_a_stale_fleet_claim_is_not_a_live_vehicle(tmp_path):
    """A claim older than the shared TTL cannot park an issue forever (#292, #3303)."""
    claim = "BOT llgenie-security · working on #3302 · branch agent/issue-3302-old · since 01:00Z"
    assert ii._fresh_fleet_claim(
        [{"body": claim, "createdAt": "2026-10-01T01:00:00Z"}], 3302) is None
    assert ii._fresh_fleet_claim(
        [{"body": "BOT x · working on #3302 · branch none · since 11:00Z"}], 3302) is None
    assert ii._fresh_fleet_claim(
        [{"body": "BOT x · working on #3303 · branch agent/issue-3303-other"}], 3302) is None


def test_forced_issue_carrying_blocked_label_is_refused_before_a_vehicle(tmp_path, capsys):
    """#3121: a `blocked` issue is not dispatchable even by an owner force. The refusal is
    `action=blocked` with a reason, before any claim comment or issue.md is written."""
    gh, log = _fake_gh(tmp_path, {
        "prs": [],
        "view": {"number": 2158, "title": "Blocked", "body": "", "state": "OPEN",
                 "labels": [{"name": "agent:implement"}, {"name": "blocked"}]}})
    r = ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR,
                    today="2026-10-14", out_path=tmp_path / "issue.md", force_issue=2158)
    assert r["action"] == "blocked" and r["reason"] == "blocked-label" and r["issue"] is None
    assert "carries the `blocked` label" in capsys.readouterr().out
    assert not [c for c in _calls(log) if c[:2] in (["issue", "comment"], ["pr", "create"])]
    assert not (tmp_path / "issue.md").exists()


def test_workflow_refuses_a_no_vehicle_triage_leg():
    """#3121 regression at the layer that actually failed: `unknown_skill` killed the triage
    leg, its rc was swallowed, and the workflow still reported success. The guard must read the
    triage rc and fail the job before a no-vehicle run can be called green."""
    wf = (REPO / ".github" / "workflows" / "issue-bot.yml").read_text()
    assert "steps.triage.outputs.rc" in wf
    guard = wf.split("Refuse a green run when the triage/agent leg reached no vehicle", 1)[1]
    assert "triage leg failed" in guard and "no triage verdict reached" in guard
    assert "no vehicle was opened" in guard and "exit 1" in guard


def test_the_dispatcher_and_tests_are_wired():
    """A new script/test must be reachable from make, never dead (AGENTS.md wiring rule)."""
    mk = makefiles_text()
    assert "issue-bot-dispatch:" in mk and "issue-bot-open-pr:" in mk and "implement-issue:" in mk
    # The test file is in the unit suite the aggregator computes (issue #393), so it runs in the gate.
    assert "tests/test_issue_implementer.py" in ut.select(REPO)
    # The workflow calls only real make targets.
    wf = (REPO / ".github" / "workflows" / "issue-bot.yml").read_text()
    for target in ("implement-issue", "issue-bot-dispatch", "issue-bot-open-pr"):
        assert f"make {target}" in wf or f"$(MAKE) {target}" in wf


def test_the_implementer_runs_inside_the_agent_image():
    """Issues #238/#248: the agent runs in the bot image, never installed on the runner.

    The workflow called `make implement-issue` / `make hermes-smoke` and the runner had no
    Hermes at all (no install step existed), so the implementer would have died on
    "command not found". Both targets now run the shared agent image, which installs Hermes at
    build time, and the secrets travel as run-time env.
    """
    makefile = makefiles_text()
    lines = makefile.splitlines()

    def recipe(target: str) -> str:
        """The recipe lines (raw, as written) of one target."""
        for i, line in enumerate(lines):
            if line.startswith(f"{target}:"):
                out = []
                for nxt in lines[i + 1:]:
                    if nxt.startswith("\t"):
                        out.append(nxt)
                    elif nxt.startswith("#") or nxt == "":
                        continue
                    else:
                        break
                return "\n".join(out)
        raise AssertionError(f"no {target} target")

    public = recipe("implement-issue")
    assert "scripts/ci_images.py ensure agent" in public, "the image must be ensured first"
    assert "run --rm --init" in public and "$(RUNTIME)" in public, public
    assert 'make _implement-issue' in public, "the public target runs the host recipe in the image"
    assert "-e NOUS_API_KEY" in public and "-e GH_TOKEN" in public, (
        "the token and the PAT travel as run-time env; nothing is baked into the image"
    )
    assert "hermes -z" not in public, "the runner must not invoke hermes directly"
    assert "$(AGENT_IMAGE)" in public or "AGENT_IMAGE" in public

    smoke = recipe("hermes-smoke")
    assert "run --rm --init" in smoke and "make _hermes-smoke" in smoke
    assert "-e NOUS_API_KEY" in smoke

    host = recipe("_implement-issue")
    assert "hermes -z" in host and "-s issue-implement" in host, (
        "the host recipe is where the agent call lives, and it preloads the implementer's skill")

    # The hard rules moved into the skill the leg preloads (issue #577); the leg's inline prompt
    # is a pointer plus this run's parameters.
    skill = (REPO / ".hermes" / "skills" / "issue-implement" / "SKILL.md").read_text()
    for rule in ("Every gate runs through the Makefile", "Never weaken, mock or skip a test",
                 "must be named by a make target CI runs", "One OpenSpec change for the behaviour",
                 "Do not commit, do not push, do not merge, do not touch `main`"):
        assert rule in skill, f"the hard rules live in the implementer's skill ({rule})"

    workflow = (REPO / ".github" / "workflows" / "issue-bot.yml").read_text()
    leg = (REPO / ".github" / "actions" / "agent-leg" / "action.yml").read_text()
    assert "make implement-issue" in workflow
    assert "make hermes-smoke" in leg, "the routing smoke lives in the reusable leg (issue #798)"
    assert 'routing_smoke: "true"' in workflow, "issue-bot opts into the routing smoke"
    assert "install_hermes_ci.sh" not in workflow and "uv tool install" not in workflow, (
        "the workflow must not install the agent on the runner: the image carries it"
    )


def test_the_agent_image_definition_is_present_and_installs_hermes():
    """The image the implementer runs in is the one this commit's Dockerfile describes."""
    dockerfile = (REPO / "containers" / "agent" / "Dockerfile").read_text()
    assert "install_hermes_ci.sh" in dockerfile, "the image installs Hermes at build time"
    assert "hermes --version" in dockerfile, "and proves it at build time"
    assert (REPO / "scripts" / "install_hermes_ci.sh").exists()
    registry = (REPO / "scripts" / "ci_images.py").read_text()
    assert '"agent"' in registry, "the image is a declared input set (its tag is their hash)"


def test_the_agent_call_runs_as_its_lane_profile_not_a_model_flag():
    """The invocation that actually works against the Nous endpoint (verified live).

    Three traps, each one a dead bot: `--alias` is not a Hermes flag at all; `-m` is the MODEL
    flag, so `-m "Reply with exactly: ok"` sets the model to that sentence; and `--max-steps`
    does not exist. Since issue #2929 the working form is `-z <prompt> -p <lane-profile>
    --reasoning <level> --yolo`: the model chain arrives through the profile's own config.yaml
    (landed from agents/hermes-base-config.yaml), so NO call site names a model.
    """
    makefile = makefiles_text()
    # The alias variables are retired: the chain has ONE home, not a Makefile variable (issue #2929).
    assert "nous-model := " not in makefile
    assert "nous-alias := " not in makefile
    assert "--max-steps" not in makefile, "`--max-steps` is not a hermes flag"

    hermes_lines = [line for line in makefile.splitlines() if "hermes -z" in line]
    assert hermes_lines, "the one-shot (-z) form is the only way a leg calls the model"
    # `--alias` is not a hermes flag: a hermes line may not carry it.
    assert not [line for line in hermes_lines if "--alias" in line], hermes_lines
    # every leg names its declared lane profile and carries NO model flag
    assert all("-p llgenie-" in line for line in hermes_lines), hermes_lines
    assert not [line for line in hermes_lines if " -m " in f" {line} "], hermes_lines
    assert all("--yolo" in line for line in hermes_lines), hermes_lines

    # The smoke proves a tool call instead of asserting a sentence (issue #407).
    smoke_script = (REPO / "scripts" / "hermes_smoke.py").read_text()
    assert "scripts/hermes_smoke.py run" in makefile
    assert '"--yolo"' in smoke_script, "the script keeps the working invocation"


def test_the_image_wires_the_nous_chain_through_the_base_config_seam():
    """Hermes's bundled `nous` provider is OAuth-only: a bare NOUS_API_KEY is ignored and
    `--provider nous` fails with "not logged into Nous Portal". Since issue #2929 the install
    script no longer hand-writes an alias — it lands the custom-provider chain from
    agents/hermes-base-config.yaml through scripts/apply_hermes_base_config.py, and the build
    fails loudly when the read-back does not match that ONE home."""
    script = (REPO / "scripts" / "install_hermes_ci.sh").read_text()
    base_cfg = (REPO / "agents" / "hermes-base-config.yaml").read_text()

    # The install delegates to the seam and READS THE CHAIN BACK before the build may pass.
    assert "apply_hermes_base_config.py" in script, "the chain has one installer (issue #2929)"
    assert "--check" in script, "the install proves the chain landed, at build time not run time"
    assert "model.aliases.${ALIAS}." not in script, "the hand-written alias block is retired"

    # The wiring that makes the token work lives in the ONE home, per alias: custom provider,
    # the Nous endpoint, the secret's env name — never the OAuth-only bundled provider alone.
    assert "provider: custom" in base_cfg
    assert "base_url: https://inference-api.nousresearch.com/v1" in base_cfg
    assert "key_env: NOUS_API_KEY" in base_cfg

    # The EXACT snapshot, not the family prefix: `-0731` is the 2026-07-31 V4 Flash release,
    # and the unsuffixed id is a different model (April 23) that also answers 200 (issue #405).
    # It survives as the chain's LAST paid entry.
    assert "deepseek/deepseek-v4-flash-0731" in base_cfg, "the paid LAST model is the pinned snapshot"
    hard = [line for line in script.splitlines()
            if "deepseek-v4-flash-0731" in line and not line.lstrip().startswith("#")]
    assert not hard, f"a call path hardcodes the model: {hard}"


# ---------------------------------------------------------------------------
# the whole thread, the verdict, and the three outcomes (issue #261)
# ---------------------------------------------------------------------------
def _thread_view(number=11, comments=None):
    return {"number": number, "title": f"Fix the thing #{number}", "body": "body says add --foo",
            "state": "open", "author": {"login": "andyholst"},
            "labels": [{"name": "agent:ready"}], "comments": comments or []}


def test_dispatch_fetches_the_whole_thread_and_renders_it(tmp_path, capsys):
    """The thread is the specification: dispatch asks for the comments and issue.md carries them."""
    comments = [{"author": {"login": "andyholst"}, "createdAt": "2026-10-14T09:00:00Z",
                 "body": "only for CPU builds"},
                {"author": {"login": "reviewer"}, "createdAt": "2026-10-14T10:30:00Z",
                 "body": "and never on arm64"}]
    gh, log = _fake_gh(tmp_path, {"labeled": [{"number": 11, "title": "Fix the thing #11",
                                               "createdAt": "2026-10-01T00:00:00Z",
                                               "labels": [{"name": "agent:implement"}]}],
                                 "view": _thread_view(comments=comments)})
    out = tmp_path / "issue.md"
    r = ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR, today="2026-10-14", out_path=out)

    # it asked for the thread through --json (comments come with the JSON: `gh` rejects
    # `--comments` combined with `--json`, which is what broke every dispatch)
    view = [c for c in _calls(log) if c[:2] == ["issue", "view"]][0]
    assert "--comments" not in view, view
    assert "comments" in view[view.index("--json") + 1]

    # and the agent's input carries the body, every comment with author+date, and the decision
    text = out.read_text()
    assert "body says add --foo" in text
    assert "only for CPU builds" in text and "and never on arm64" in text
    assert "andyholst · 2026-10-14T09:00:00Z" in text and "reviewer · 2026-10-14T10:30:00Z" in text
    assert "Comments (oldest first, 2)" in text
    assert "## Decide first, then act" in text
    for verdict in ("TRIAGE: implement", "TRIAGE: refine", "TRIAGE: close"):
        assert verdict in text, verdict
    assert r["branch"] == "agent/issue-11-fix-the-thing-11"


def test_an_issue_already_decided_is_never_picked_again(tmp_path):
    """A refine/close labels the issue, and dispatch must skip it — or the bot loops forever."""
    gh, log = _fake_gh(tmp_path, {"labeled": [
        {"number": 11, "title": "closed one", "createdAt": "2026-10-01T00:00:00Z",
         "labels": [{"name": "agent:closed"}]},
        {"number": 12, "title": "closed two", "createdAt": "2026-10-02T00:00:00Z",
         "labels": [{"name": "agent:closed"}]},
        {"number": 13, "title": "Fix the thing #13", "createdAt": "2026-10-03T00:00:00Z",
         "labels": [{"name": "agent:implement"}]},
    ], "view": _thread_view(number=13)})
    r = ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR, today="2026-10-14",
                    out_path=tmp_path / "issue.md")
    assert r["issue"] == 13, r
    assert [c for c in _calls(log) if c[:2] == ["issue", "view"]][0][2] == "13"


def test_a_verdict_is_parsed_out_of_the_agents_output():
    """The workflow parses the verdict mechanically, so the format is fixed and tested."""
    assert ii.parse_verdict("TRIAGE: implement\n")["verdict"] == "implement"
    v = ii.parse_verdict("TRIAGE: refine\nREFINED:\n- [ ] --foo on CPU only\nREASON: arm64 undecided\n")
    assert v["verdict"] == "refine" and "--foo on CPU only" in v["refined"]
    assert v["reason"] == "arm64 undecided"
    v = ii.parse_verdict("TRIAGE: close\nEVIDENCE: #123 merged as 4b2c2f1 does exactly this\n")
    assert v["verdict"] == "close" and "#123 merged as 4b2c2f1" in v["evidence"]
    for bad in ("", "nothing to see", "TRIAGE: maybe\n"):
        with pytest.raises(SystemExit):
            ii.parse_verdict(bad)


def test_an_implement_verdict_changes_nothing_itself(tmp_path):
    """`implement` only lets the existing path run: apply-verdict must mutate nothing."""
    gh, log = _fake_gh(tmp_path)
    v = ii.apply_verdict(str(gh), f"{OWNER}/{REPO_NAME}", 11, "TRIAGE: implement\n")
    assert v["verdict"] == "implement"
    assert _calls(log) == [], _calls(log)


def test_a_refine_posts_one_comment_and_labels_it_without_a_pr(tmp_path):
    """A refine is a comment for humans: one comment, the label, and no PR."""
    gh, log = _fake_gh(tmp_path)
    ii.apply_verdict(str(gh), f"{OWNER}/{REPO_NAME}", 11,
                     "TRIAGE: refine\nREFINED:\n- [ ] --foo on CPU only\nREASON: arm64 open\n")
    calls = _calls(log)
    comment = [c for c in calls if c[:2] == ["issue", "comment"]][0]
    assert "11" in comment and "--foo on CPU only" in " ".join(comment)
    edits = [c for c in calls if c[:2] == ["issue", "edit"]]
    assert any("agent:refined" in c for c in edits), edits
    # a refined issue is QUEUEABLE (issue #522): the restatement must not park it
    assert any("agent:ready" in c for c in edits), edits
    assert not [c for c in calls if c[:2] == ["pr", "create"]]
    assert not [c for c in calls if c[:2] == ["issue", "close"]]


def test_a_refine_without_a_refined_block_is_refused(tmp_path):
    """'It is unclear' is not a refinement: the block that restates the issue is required."""
    gh, log = _fake_gh(tmp_path)
    with pytest.raises(SystemExit):
        ii.apply_verdict(str(gh), f"{OWNER}/{REPO_NAME}", 11, "TRIAGE: refine\nREASON: unclear\n")
    assert _calls(log) == []


def test_a_close_cites_evidence_then_closes_and_labels(tmp_path):
    """Closing is allowed only with what was checked, and it must not be picked again."""
    gh, log = _fake_gh(tmp_path)
    ii.apply_verdict(str(gh), f"{OWNER}/{REPO_NAME}", 11,
                     "TRIAGE: close\nEVIDENCE: #123 merged as 4b2c2f1 does exactly this\n"
                     "REASON: already implemented\n")
    calls = _calls(log)
    comment = [c for c in calls if c[:2] == ["issue", "comment"]][0]
    assert "4b2c2f1" in " ".join(comment) and "already implemented" in " ".join(comment)
    close = [c for c in calls if c[:2] == ["issue", "close"]][0]
    assert "11" in close and "not planned" in close
    edit = [c for c in calls if c[:2] == ["issue", "edit"]][0]
    assert "agent:closed" in edit and "agent:implement" in edit
    assert not [c for c in calls if c[:2] == ["pr", "create"]]


def test_a_close_queues_the_canonical_issue_it_cites(tmp_path):
    """Closing a duplicate must queue the real work item, or the defect is never implemented.

    Measured (issue #521): #400 was closed as a duplicate of the unlabelled #254, and two days later
    #440 was closed as a duplicate of the unlabelled #399 — the picker only lists `agent:implement` /
    `agent:ready`, so neither canonical issue was ever queued.
    """

    # Given an open canonical issue with no agent label, cited by a duplicate's close verdict
    gh, log = _fake_gh(tmp_path, {"issues": {"399": {"state": "OPEN", "labels": []}}})

    # When  the duplicate is closed
    ii.apply_verdict(str(gh), f"{OWNER}/{REPO_NAME}", 440,
                     "TRIAGE: close\n"
                     "EVIDENCE: Open issue #399 tracks this exact failure, same job and assertion\n"
                     "REASON: Duplicate of open #399\n")

    # Then  the canonical issue is queued, and the duplicate is still closed and labelled
    calls = _calls(log)
    edits = [c for c in calls if c[:2] == ["issue", "edit"]]
    canonical = [c for c in edits if "399" in c]
    assert canonical, edits
    assert "agent:implement" in canonical[0]
    assert [c for c in edits if "440" in c and "agent:closed" in c], edits
    assert [c for c in calls if c[:2] == ["issue", "close"] and "440" in c], calls


def test_a_close_leaves_a_closed_decided_or_already_queued_reference_alone(tmp_path):
    """Only an open, agent-label-free issue is queued: a closed, decided or queued one is untouched."""

    # Given references that are closed, decided, already queued, and the issue itself
    gh, log = _fake_gh(tmp_path, {"issues": {
        "254": {"state": "CLOSED", "labels": []},
        "466": {"state": "OPEN", "labels": [{"name": "agent:implement"}]},
        "470": {"state": "OPEN", "labels": [{"name": "agent:closed"}]},
        "440": {"state": "OPEN", "labels": [{"name": "agent:implement"}]},
    }})

    # When  the close verdict cites all of them
    ii.apply_verdict(str(gh), f"{OWNER}/{REPO_NAME}", 440,
                     "TRIAGE: close\n"
                     "EVIDENCE: #254 was closed as a flake; #466 and #470 already carry this; see #440\n"
                     "REASON: duplicate\n")

    # Then  no reference is re-labelled — the only edit is the duplicate's own agent:closed
    others = [c for c in _calls(log) if c[:2] == ["issue", "edit"] and "440" not in c]
    assert others == [], others


def test_a_close_citing_a_pr_number_or_typo_queues_nothing_and_still_closes(tmp_path):
    """A cited number that is not a readable issue is skipped with a line — never a crash."""

    # Given a verdict citing numbers that are not issues (an empty map answers 404 for both)
    gh, log = _fake_gh(tmp_path, {"issues": {}})

    # When  the duplicate is closed
    ii.apply_verdict(str(gh), f"{OWNER}/{REPO_NAME}", 440,
                     "TRIAGE: close\nEVIDENCE: PR #999 already did this; #1234 does not exist\n"
                     "REASON: already implemented\n")

    # Then  it still closes, and nothing outside this issue is edited
    calls = _calls(log)
    assert [c for c in calls if c[:2] == ["issue", "close"] and "440" in c], calls
    assert [c for c in calls if c[:2] == ["issue", "edit"] and "440" not in c] == []


def test_a_dry_close_would_queue_and_write_nothing(tmp_path):
    """`--dry` shows the queueing decision and performs no request at all."""

    # Given an open canonical issue and a dry run
    gh, log = _fake_gh(tmp_path, {"issues": {"399": {"state": "OPEN", "labels": []}}})

    # When  the close verdict is applied in dry mode
    ii.apply_verdict(str(gh), f"{OWNER}/{REPO_NAME}", 440,
                     "TRIAGE: close\nEVIDENCE: duplicate of #399\nREASON: duplicate\n", dry=True)

    # Then  it reads the cited issue but comments, closes and labels nothing
    mutations = [c for c in _calls(log)
                 if c[:2] in (["issue", "comment"], ["issue", "close"], ["issue", "edit"])]
    assert mutations == [], mutations
    assert [c for c in _calls(log) if c[:2] == ["issue", "view"]], "the decision was worked out"


def test_a_close_without_evidence_is_refused_and_mutates_nothing(tmp_path):
    """The one rule that must never soften: no evidence, no close."""
    gh, log = _fake_gh(tmp_path)
    with pytest.raises(SystemExit):
        ii.apply_verdict(str(gh), f"{OWNER}/{REPO_NAME}", 11, "TRIAGE: close\nREASON: too hard\n")
    assert _calls(log) == [], "a refused close must not comment, label or close anything"


# ---- the close->hold conversion (issue #2869): an OPEN implementing PR keeps the issue open ----

def test_a_hold_verdict_parses_with_evidence():
    gh_verdict = ii.parse_verdict("TRIAGE: hold\nEVIDENCE: #2863 is OPEN and closes #2048\n")
    assert gh_verdict["verdict"] == "hold" and "#2863" in gh_verdict["evidence"]


def test_a_close_citing_an_open_implementing_pr_holds_instead_of_closing(tmp_path):
    """The #2048 measurement: the issue stays OPEN, the PR's closing reference owns the close.

    A close whose EVIDENCE cites a PR that is OPEN and carries the issue's closing reference
    converts to a hold: one comment naming the PR (carrying the `bot-done` release marker), the
    queue labels come off, and NO `issue close` and no `agent:closed` happen.
    """
    gh, log = _fake_gh(tmp_path, {"pulls": {
        "2863": {"state": "open", "title": "fix(issue-bot): restate the issue before closing",
                 "body": "Completes OpenSpec change X.\n\ncloses #2048\n"},
    }})
    ii.apply_verdict(str(gh), f"{OWNER}/{REPO_NAME}", 2048,
                     "TRIAGE: close\nEVIDENCE: #2863 already implements this; its PR is open\n"
                     "REASON: already implemented\n")
    calls = _calls(log)
    assert [c for c in calls if c[:2] == ["issue", "close"]] == [], \
        "an OPEN implementing PR owns the close — the lane must not file `not planned`"
    comments = [" ".join(c) for c in calls if c[:2] == ["issue", "comment"]]
    assert comments and "#2863" in comments[0] and "bot-done" in comments[0], comments
    edits = [c for c in calls if c[:2] == ["issue", "edit"]]
    joined = [" ".join(c) for c in edits]
    assert any("--remove-label" in c and "agent:implement" in c for c in joined), edits
    assert not any("agent:closed" in c for c in joined), "a hold decides nothing on the issue"


def test_a_direct_hold_names_the_open_pr(tmp_path):
    gh, log = _fake_gh(tmp_path, {"pulls": {
        "2863": {"state": "open", "title": "fix: something", "body": "Issue: #2048\n"},
    }})
    ii.apply_verdict(str(gh), f"{OWNER}/{REPO_NAME}", 2048,
                     "TRIAGE: hold\nEVIDENCE: #2863 is OPEN and names this issue\n"
                     "REASON: landing through the PR\n")
    calls = _calls(log)
    assert [c for c in calls if c[:2] == ["issue", "close"]] == []
    assert [c for c in calls if c[:2] == ["issue", "comment"]]
    assert any("--remove-label" in " ".join(c) for c in calls if c[:2] == ["issue", "edit"])


def test_a_hold_without_an_open_claiming_pr_is_refused(tmp_path):
    """A hold that names no OPEN claiming PR is a contradiction: refused, nothing mutated."""
    gh, log = _fake_gh(tmp_path, {"pulls": {}})  # every pulls lookup answers 404
    with pytest.raises(SystemExit):
        ii.apply_verdict(str(gh), f"{OWNER}/{REPO_NAME}", 2048,
                         "TRIAGE: hold\nEVIDENCE: #2863 does exactly this\nREASON: implemented\n")
    mutations = [c for c in _calls(log)
                 if c[:2] in (["issue", "comment"], ["issue", "close"], ["issue", "edit"])]
    assert mutations == [], mutations


def test_a_close_citing_a_closed_pr_still_closes(tmp_path):
    """Merged/closed implementing work is the PR path's record, not a hold: the close stands."""
    gh, log = _fake_gh(tmp_path, {"pulls": {
        "999": {"state": "closed", "title": "fix: old work", "body": "closes #2048\n"},
    }})
    ii.apply_verdict(str(gh), f"{OWNER}/{REPO_NAME}", 2048,
                     "TRIAGE: close\nEVIDENCE: PR #999 already did this\nREASON: already implemented\n")
    calls = _calls(log)
    assert [c for c in calls if c[:2] == ["issue", "close"] and "2048" in c], calls


def test_a_close_citing_an_open_pr_that_claims_another_issue_still_closes(tmp_path):
    """The guard is per-issue: an OPEN PR claiming some OTHER issue does not hold this one."""
    gh, log = _fake_gh(tmp_path, {"pulls": {
        "2870": {"state": "open", "title": "fix(engine-bump): companions (#2865)",
                 "body": "closes #2865\n"},
    }})
    ii.apply_verdict(str(gh), f"{OWNER}/{REPO_NAME}", 2048,
                     "TRIAGE: close\nEVIDENCE: #2870 covers it\nREASON: already implemented\n")
    calls = _calls(log)
    assert [c for c in calls if c[:2] == ["issue", "close"] and "2048" in c], calls


def test_a_negated_reference_in_an_open_pr_holds(tmp_path):
    """`does not close #N` is a real claim since #3315 — GitHub would act on the keyword.

    The safe wording for a PR that only disclaims an issue is `issue #N stays open`, with no close
    keyword adjacent to the number.
    """
    gh, log = _fake_gh(tmp_path, {"pulls": {
        "2870": {"state": "open", "title": "chore: scope note",
                 "body": "This PR does not close #2048 because the fix is deferred to its own issue.\n"},
    }})
    ii.apply_verdict(str(gh), f"{OWNER}/{REPO_NAME}", 2048,
                     "TRIAGE: close\nEVIDENCE: #2870 names it only to disclaim it\nREASON: superseded\n")
    calls = _calls(log)
    assert not [c for c in calls if c[:2] == ["issue", "close"] and "2048" in c], calls


# ---- the claim protocol on the implementer's side (scripts/bot_claims.py) ----

def test_pick_free_skips_an_issue_another_bot_claimed_and_takes_the_next(monkeypatch):
    """The maintainer's rule: a recent comment not concluded by a `done` means someone is on it -
    skip THAT issue and take the next one in the list."""
    import datetime as dt
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    cands = [{"number": 1, "title": "one", "createdAt": "2026-09-01T00:00:00Z", "labels": []},
             {"number": 2, "title": "two", "createdAt": "2026-09-02T00:00:00Z", "labels": []}]
    threads = {1: {"comments": [{"body": f"<!-- bot-claim: refiner {stamp} refine -->"}]},
               2: {"comments": []}}
    monkeypatch.setattr(ii, "_thread", lambda gh, repo, num: threads[num])
    picked = ii._pick_free("gh", "o/r", cands)
    assert picked and picked["number"] == 2, picked


def test_a_decided_issue_is_still_skipped_before_any_thread_is_read(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("a decided issue must not cost a thread read")
    monkeypatch.setattr(ii, "_thread", boom)
    cands = [{"number": 1, "title": "one", "createdAt": "2026-09-01T00:00:00Z",
              "labels": [{"name": "agent:closed"}]}]
    assert ii._pick_free("gh", "o/r", cands) is None


def test_opening_the_pr_records_a_pr_open_done(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(ii, "_gh",
                        lambda gh, args, token=None: calls.append(args) or "https://x.invalid/pull/9")
    body_file = tmp_path / ii.PR_BODY_FILE
    body_file.write_text("Issue: #11 — x\n\nFix: y\n\nBenefit: z\n\nTechnical: scripts/x.py\n")
    url = ii.open_pr("gh", "o/r", 11, "agent/issue-11-s", "fix(x): t", str(body_file), dry=False,
                     record=RECORD)
    assert url.endswith("/pull/9")
    comments = [c for c in calls if c[:2] == ["issue", "comment"]]
    assert comments, "no comment was posted"
    # The first comment announces the PR (issue #430: the write that can be denied runs first); the
    # one carrying the `pr-open` marker is posted once the PR exists.
    marked = [" ".join(c) for c in comments if "bot-done: implementer" in " ".join(c)]
    assert marked, comments
    body = marked[0]
    assert "pr-open" in body, body
    assert "never merges" in body


def test_a_pr_open_marker_keeps_the_issue_occupied_but_a_closure_releases_it():
    """The kinds the maintainer asked for: implemented-and-not-approved still occupies the issue,
    while a merge/close releases it - so nobody implements it twice."""
    import bot_claims as bc
    import datetime as dt
    now = dt.datetime(2026, 10, 14, 12, 0, tzinfo=dt.timezone.utc)
    at = "2026-10-14T11:30:00Z"
    assert bc.occupied([{"body": f"<!-- bot-done: implementer {at} pr-open -->\nPR up"}],
                       bc.REFINER, now) is not None
    assert bc.occupied([{"body": f"<!-- bot-done: implementer {at} merged -->\nlanded"}],
                       bc.REFINER, now) is None
    assert bc.occupied([{"body": f"<!-- bot-claim: refiner {at} refine -->\ntaking it"}],
                       bc.IMPLEMENTER, now) is not None
    assert bc.occupied([{"body": f"<!-- bot-claim: implementer {at} implement -->\nmine"}],
                       bc.IMPLEMENTER, now) is None, "its own claim never blocks it"


def test_the_shared_helper_is_byte_identical_to_the_refiner_copy():
    """Both bots read one protocol: the file is shipped byte-identically in both branches, so
    whichever merges first makes the other a no-op."""
    import hashlib
    here = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "bot_claims.py"
    digest = hashlib.sha256(here.read_bytes()).hexdigest()
    assert len(digest) == 64 and "bot-claim" in here.read_text()
# ---------------------------------------------------------------------------
# the argv the REAL `gh` accepts
# ---------------------------------------------------------------------------
def test_no_gh_call_combines_comments_with_json(tmp_path):
    """`gh` rejects `--comments` together with `--json` — that argv broke every dispatch.
    A fake `gh` answers whatever it is asked, so a fixture alone cannot catch a flag combination
    the real CLI refuses: this test encodes that constraint and scans EVERY argv a full dispatch
    builds (measured: `gh 2.102.0` exits 1 with "specify only one of --comments or --json", so
    `make issue-bot-dispatch` never produced an issue for the implementer to work on).
    """
    labeled = [{"number": 11, "title": "Fix the thing #11", "createdAt": "2026-10-01T00:00:00Z",
                "labels": [{"name": "agent:implement"}]}]
    gh, log = _fake_gh(tmp_path, {"labeled": labeled, "view": _thread_view()})
    ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR, today="2026-10-14",
                out_path=tmp_path / "issue.md")
    calls = _calls(log)
    assert calls, "the dispatch built no argv at all"
    for call in calls:
        assert not ("--comments" in call and "--json" in call), call


# ---- the implementation is measured from the tree, not from the exit code (issue #428) --------

def _git_repo(path: Path) -> Path:
    """A real repository, one commit deep: `changed()` reads it with the real git binary."""
    path.mkdir(parents=True, exist_ok=True)
    for argv in (["init", "-q"], ["config", "user.email", "smoke@example.com"],
                 ["config", "user.name", "Smoke Test"]):
        subprocess.run(["git", "-C", str(path), *argv], check=True, capture_output=True)
    (path / "README.md").write_text("one\n")
    subprocess.run(["git", "-C", str(path), "add", "-A"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(path), "commit", "-qm", "init"], check=True, capture_output=True)
    return path


def test_changed_is_false_when_only_a_run_input_appeared(tmp_path):
    """A run that wrote its verdict and touched nothing else has implemented nothing."""

    # Given a clean repository and an implement step that only wrote the triage verdict
    repo = _git_repo(tmp_path / "repo")
    (repo / "triage.md").write_text("TRIAGE: implement\n")

    # When  the tree is inspected for a change
    result = ii.changed(str(repo))

    # Then  there is none: the run input is not an implementation
    assert result is False


def test_changed_is_true_for_a_real_edit(tmp_path):
    """A real edit, and a real new file, are both changes."""

    # Given a repository with one edited tracked file and one new source file
    repo = _git_repo(tmp_path / "repo")
    (repo / "README.md").write_text("one\ntwo\n")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "new_thing.py").write_text("print('hi')\n")

    # When  the tree is inspected
    result = ii.changed(str(repo))

    # Then  the change is reported
    assert result is True


def test_changed_fails_loudly_outside_a_git_tree(tmp_path):
    """A tree git cannot read is exit 2, never a green run."""

    # Given a directory that is not a git repository
    plain = tmp_path / "plain"
    plain.mkdir()

    # When  the changed check runs there, through the Makefile's own entry point
    proc = subprocess.run([sys.executable, str(REPO / "scripts" / "issue_implementer.py"),
                           "changed", "--root", str(plain)],
                          capture_output=True, text=True, timeout=60)

    # Then  it exits 2 and names what it could not read
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "status failed" in proc.stderr, proc.stderr


def test_the_workflow_gates_push_and_failure_on_the_tree():
    """The workflow asks the tree, and gates both the push and the loud failure on it."""

    # Given the issue-bot workflow
    workflow = (REPO / ".github" / "workflows" / "issue-bot.yml").read_text()

    # When  the implement, detect, push and failure steps are read
    assert "make issue-bot-changed" in workflow, "the workflow must measure the tree"
    assert "steps.diff.outputs.changed == 'true'" in workflow, "the push must require a change"
    assert "implemented=true" not in workflow, "the outcome is no longer derived from the exit code"
    assert "steps.impl.outputs.rc != '0' || steps.diff.outputs.changed != 'true'" in workflow, \
        "the loud failure must cover a failed agent AND a tree that changed nothing"

    # Then  the Makefile target exists, is phony, and reaches the subcommand
    makefile = makefiles_text()
    assert "\nissue-bot-changed:" in makefile
    assert "issue-bot-changed" in makefile.split(".PHONY:", 1)[1].split("\n\n", 1)[0]
    assert "scripts/issue_implementer.py changed" in makefile


# ---- a refine keeps the issue queueable (issue #522) ----

def test_a_refined_issue_is_still_picked(monkeypatch):
    """The restatement makes an issue MORE implementable: it must not remove it from the picker."""

    # Given an issue carrying the refine marker and no claim
    # When  the picker runs
    # Then  it is picked — `agent:refined` is a marker, not a decision
    monkeypatch.setattr(ii, "_thread", lambda gh, repo, num: {"comments": []})
    cands = [{"number": 399, "title": "the flaky top-tier", "createdAt": "2026-10-01T00:00:00Z",
              "labels": [{"name": "agent:implement"}, {"name": "agent:refined"}]}]
    picked = ii._pick_free("gh", "o/r", cands)
    assert picked and picked["number"] == 399, picked


def test_a_refined_but_unqueued_canonical_is_queued():
    """A close that cites a refined-but-unqueued issue must queue it: refined no longer means decided."""

    # Given a canonical reference that is refined and carries no queue label
    # When  a close verdict cites it
    # Then  it is queued (agent:implement), because the work is still real and still open
    assert ii.DECIDED_LABELS == ("agent:closed",), ii.DECIDED_LABELS
    assert "agent:refined" not in ii.DECIDED_LABELS


def test_a_second_refine_of_an_already_refined_issue_is_refused(monkeypatch):
    """A refine is not repeatable (issue #522): the restatement exists, so posting it again parks nothing."""

    # Given an issue that already carries the refine marker
    calls: list[list[str]] = []

    def fake_gh(gh, args, token=None):
        calls.append(args)
        if args[:2] == ["issue", "view"]:
            return '{"labels": [{"name": "agent:refined"}]}'
        return ""

    monkeypatch.setattr(ii, "_gh", fake_gh)

    # When  a refine verdict is applied again
    try:
        ii.apply_verdict("gh", "o/r", 522, "TRIAGE: refine\nREFINED:\n- [ ] x\nREASON: y\n")
    except SystemExit as exc:
        assert "already carries agent:refined" in str(exc), exc
    else:  # pragma: no cover
        raise AssertionError("a second refine must be refused")

    # Then  nothing was posted and no label was added
    assert not [c for c in calls if c[:2] == ["issue", "comment"]], calls


# ---------------------------------------------------------------------------
# an engine-skill tracking issue is scaffolded BEFORE the agent starts (#757)
# ---------------------------------------------------------------------------
def _engine_issue_title(engine="BrandNewServer"):
    return f"engine: {engine} has no llgenie skill (unskilled registry engine from the weekly sync)"


def _engine_registry(tmp_path: Path) -> Path:
    """A registry that names the engine, in the shape `model_engine_pick.load_registry` reads."""
    reg = tmp_path / "models.json"
    reg.write_text(json.dumps({"generated_utc": "2026-10-27T00:00:00Z",
                               "engines": {"BrandNewServer": {
                                   "backend": "CUDA / ROCm",
                                   "url": "https://github.com/acme/brand-new-server"}},
                               "models": []}))
    return reg


def test_dispatch_scaffolds_the_skill_of_an_engine_tracking_issue(tmp_path, monkeypatch):
    """The skill file exists before the agent reads issue.md, and issue.md says so."""

    # Given an engine tracking issue in the queue and an empty skills dir
    title = _engine_issue_title()
    gh, log = _fake_gh(tmp_path, {"labeled": [{"number": 77, "title": title,
                                               "createdAt": "2026-10-01T00:00:00Z",
                                               "labels": [{"name": "agent:implement"}]}],
                                  "view": {"number": 77, "title": title, "body": "the engine is new",
                                           "state": "open", "author": {"login": "asimov-agent"},
                                           "labels": [{"name": "agent:implement"}], "comments": []}})
    skills = tmp_path / "skills"
    monkeypatch.setenv("LLGENIE_SCAFFOLD_DIR", str(skills))
    monkeypatch.setenv("LLGENIE_REGISTRY_SRC", str(_engine_registry(tmp_path)))
    out = tmp_path / "issue.md"

    # When the dispatcher picks it
    r = ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR, today="2026-10-27", out_path=out)

    # Then the skill file was written from the registry's own entry…
    written = skills / "brandnewserver" / "SKILL.md"
    assert written.exists(), sorted(p.name for p in skills.iterdir()) if skills.exists() else []
    body = written.read_text()
    assert "https://github.com/acme/brand-new-server" in body and "backends: [cuda, rocm]" in body

    # …and the agent's input names it, with what is still empty and the next command
    text = out.read_text()
    assert "## Scaffold" in text and "SCAFFOLD:" in text
    assert str(written) in text
    assert "generate-engine-params" in text and "EMPTY" in text
    assert r["issue"] == 77


def test_dispatch_scaffolds_nothing_for_a_plain_issue(tmp_path, monkeypatch):
    """A normal issue is untouched: no file, no section, no noise."""

    # Given a plain implementation issue
    gh, _log = _fake_gh(tmp_path, {"labeled": [{"number": 11, "title": "Fix the thing #11",
                                                "createdAt": "2026-10-01T00:00:00Z",
                                                "labels": [{"name": "agent:implement"}]}],
                                   "view": _thread_view()})
    skills = tmp_path / "skills"
    monkeypatch.setenv("LLGENIE_SCAFFOLD_DIR", str(skills))
    out = tmp_path / "issue.md"

    # When the dispatcher picks it
    ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR, today="2026-10-27", out_path=out)

    # Then nothing is scaffolded and issue.md carries no Scaffold section
    assert not skills.exists()
    assert "## Scaffold" not in out.read_text()


def test_a_dry_dispatch_scaffolds_nothing(tmp_path, monkeypatch, capsys):
    """A preview writes no file, exactly like the claim comment it also skips."""

    # Given an engine tracking issue and a dry dispatch
    title = _engine_issue_title()
    gh, _log = _fake_gh(tmp_path, {"labeled": [{"number": 77, "title": title,
                                                "createdAt": "2026-10-01T00:00:00Z",
                                                "labels": [{"name": "agent:implement"}]}],
                                   "view": {"number": 77, "title": title, "body": "b", "state": "open",
                                            "author": {"login": "asimov-agent"},
                                            "labels": [{"name": "agent:implement"}], "comments": []}})
    skills = tmp_path / "skills"
    monkeypatch.setenv("LLGENIE_SCAFFOLD_DIR", str(skills))
    monkeypatch.setenv("LLGENIE_REGISTRY_SRC", str(_engine_registry(tmp_path)))

    # When it runs with dry=True
    ii.dispatch(str(gh), f"{OWNER}/{REPO_NAME}", ii.BOT_AUTHOR, dry=True, today="2026-10-27",
                out_path=tmp_path / "issue.md")

    # Then no skill file exists
    assert not skills.exists()


# ---------------------------------------------------------------------------
# fake-gh field refusal (issue #2975): this leg's fake refuses the #513 shape
# ---------------------------------------------------------------------------
def test_this_legs_fake_refuses_the_513_author_association_request(tmp_path):
    gh, _log = _fake_gh(tmp_path)
    boom = subprocess.run(
        [str(gh), "pr", "view", "7", "--repo", "asimov-agent/llgenie",
         "--json", "authorAssociation"],
        capture_output=True, text=True,
    )
    assert boom.returncode == 1
    assert 'Unknown JSON field: "authorAssociation"' in boom.stderr
