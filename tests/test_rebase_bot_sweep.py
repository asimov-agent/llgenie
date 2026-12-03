"""The rebase bot: which PR it picks, and what it does to that PR (issue #246).

Two halves, both real code under test:

  * the SWEEP (scripts/rebase_bot_sweep.py) decides which ONE PR needs rebasing, driven through a
    fake `gh` that records argv, so the assertions are about the exact requests it makes;
  * the ACTOR (scripts/rebase_bot.sh) is driven against a real scratch git repository with two
    conflicting branches and a stub agent, so the rebase, the conflict hand-off, the structural
    gates and the force-with-lease push are exercised for real — only the LLM is a stand-in.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
from conftest import makefiles_text  # noqa: E402  (the include-resolving Makefile reader)
from scripts import rebase_bot_sweep as rb

import gh_fake  # noqa: E402  (the shared fake-gh field guard, issue #2975)

OWNER, NAME = "asimov-agent", "llgenie"


# ------------------------------------------------------------------------------------- sweep
def _fake_gh(tmp_path: Path, opts: dict | None = None):
    opts = opts or {}
    tmp_path.mkdir(parents=True, exist_ok=True)
    log = tmp_path / "gh.log"
    # the fixtures go to disk as JSON and the stub reads them: embedding json.dumps() inside
    # generated Python source writes `false`/`true` literals, which are not Python.
    (tmp_path / "search.json").write_text(json.dumps(opts.get("search", [])))
    (tmp_path / "prs.json").write_text(json.dumps(opts.get("prs", [])))
    (tmp_path / "checks.json").write_text(json.dumps(opts.get("checks_by_pr", {})))
    (tmp_path / "comments.json").write_text(json.dumps(opts.get("comments_by_pr", {})))
    (tmp_path / "states.json").write_text(json.dumps(opts.get("states_by_pr", {})))
    (tmp_path / "mergeable.json").write_text(json.dumps(opts.get("mergeable_by_pr", {})))
    #: #2101: PRs ARMED for auto-merge (a non-empty `autoMergeRequest`), keyed by PR number.
    (tmp_path / "armed.json").write_text(json.dumps(opts.get("armed_by_pr", {})))
    #: Run states for the claim liveness probe, keyed by run id (issue #3271).
    (tmp_path / "runs.json").write_text(json.dumps(opts.get("runs_by_id", {})))
    #: PRs whose `pr checks` answers the documented non-zero: "no checks reported" (issue #801).
    (tmp_path / "nochecks.json").write_text(json.dumps(opts.get("no_checks_by_pr", [])))
    #: PRs whose `pr view --json comments` read fails hard (a real crash, not a no-checks answer).
    (tmp_path / "failcomments.json").write_text(json.dumps(opts.get("fail_comments_by_pr", [])))
    #: Per-PR staleness as the GitHub `compare` endpoint answers it (issue #2071): a map of
    #: headRefName -> {"behind": bool, "behind_by": int}. A branch missing from the map answers
    #: "fresh". `behind_by` is the #3316 read-time column (default 3 for legacy fixtures).
    (tmp_path / "compare.json").write_text(json.dumps(opts.get("behind_by_branch", {})))
    #: headRefOid -> check-run statuses at the LIVE head (#3316): a missing head has no runs.
    (tmp_path / "runs.json").write_text(json.dumps(opts.get("runs_by_head", {})))
    #: headRefName values whose `compare` read must fail (a crashed read, issue #801).
    (tmp_path / "failcompare.json").write_text(json.dumps(opts.get("fail_compare_for", [])))
    gh = tmp_path / "gh"
    gh.write_text(f'''#!{sys.executable}
import json, sys, pathlib
{gh_fake.preamble(Path(__file__).resolve().parent)}
args = sys.argv[1:]
here = pathlib.Path(__file__).parent
with open({str(log)!r}, "a") as fh:
    fh.write(json.dumps(args) + "\\n")
if args[:2] == ["search", "prs"]:
    fields = args[args.index("--json") + 1] if "--json" in args else ""
    if any(f.strip() == "comments" for f in fields.split(",")):
        sys.stderr.write('Unknown JSON field: \"comments\"\\n')
        sys.exit(1)                      # exactly what the real `gh search prs` does (#309)
    print((here / "search.json").read_text())
elif args[:2] == ["pr", "list"]:
    print((here / "prs.json").read_text())
elif args[:2] == ["pr", "view"]:
    fields = args[args.index("--json") + 1] if "--json" in args else ""
    if "autoMergeRequest" in fields:
        # #2101: the arm state — a PR armed for auto-merge whose head is green is the MERGER's.
        armf = here / "armed.json"
        arm = json.loads(armf.read_text()) if armf.exists() else {{}}
        mby2 = here / "mergeable.json"
        mb = json.loads(mby2.read_text()) if mby2.exists() else {{}}
        print(json.dumps({{"autoMergeRequest": arm.get(args[2]) or None,
                         "mergeable": mb.get(args[2], "")}}))
        sys.exit(0)
    if "mergeStateStatus" in fields:
        f = here / "states.json"
        by_pr = json.loads(f.read_text()) if f.exists() else {{}}
        seq = by_pr.get(args[2], [])
        state = seq.pop(0) if seq else "UNKNOWN"      # a sequence models the lazy computation
        by_pr[args[2]] = seq
        f.write_text(json.dumps(by_pr))
        #: when the caller also asked for `mergeable`, answer it from the PR's row (issue #1566)
        mfields = here / "mergeable.json"
        mby = json.loads(mfields.read_text()) if mfields.exists() else {{}}
        reply = {{"mergeStateStatus": state}}
        if "mergeable" in fields:
            reply["mergeable"] = mby.get(args[2], "")
        print(json.dumps(reply))
    else:
        broke = here / "failcomments.json"
        if broke.exists() and args[2] in [str(x) for x in json.loads(broke.read_text())]:
            sys.stderr.write('GraphQL: Resource not accessible (addComment)\\n')
            sys.exit(1)                  # a REAL read failure: still a hard error, never "no checks"
        f = here / "comments.json"
        by_pr = json.loads(f.read_text()) if f.exists() else {{}}
        print(json.dumps({{"comments": by_pr.get(args[2], [])}}))
elif args[:2] == ["pr", "checks"]:
    none = here / "nochecks.json"
    if none.exists() and args[2] in [str(x) for x in json.loads(none.read_text())]:
        # EXACTLY what the real `gh` does for a PR with no CI run (a DIRTY PR, issue #801).
        sys.stderr.write("no checks reported on the 'feat/%s' branch\\n" % args[2])
        sys.exit(1)
    f = here / "checks.json"
    by_pr = json.loads(f.read_text()) if f.exists() else {{}}
    states = by_pr.get(args[2], [])
    print(json.dumps([{{"state": s}} for s in states]))
elif args[:2] == ["run", "view"]:
    rf = here / "runs.json"
    by_id = json.loads(rf.read_text()) if rf.exists() else {{}}
    print(json.dumps(by_id.get(args[2], {{"status": "unknown", "conclusion": ""}})))
elif args[:1] == ["api"]:
    # `gh api repos/<repo>/compare/<base>...<head>` — the DIRECT staleness measurement (#2071).
    # The payload carries the three fields the shared definition reads: merge_base_commit.sha,
    # base_commit.sha and behind_by. "behind" means merge_base != base tip.
    spec = args[1] if len(args) > 1 else ""
    if "/check-runs" in spec:
        # #3316: live check-runs at the LIVE head sha. Only non-completed statuses defer.
        rf = here / "runs.json"
        runs = json.loads(rf.read_text()) if rf.exists() else {{}}
        sha = spec.split("/commits/")[-1].split("/")[0]
        states = runs.get(sha, [])
        print(json.dumps({{"total_count": len(states),
                          "check_runs": [{{"status": s}} for s in states]}}))
        sys.exit(0)
    head = spec.rsplit("...", 1)[-1] if "..." in spec else ""
    raw_head = head
    if len(head) == 40 and all(c in "0123456789abcdef" for c in head):
        # A fork's head is compared by immutable SHA in the read-only #3316 scan: resolve it
        # to the fixture's branch so the same compare fixture answers for either form.
        prows = json.loads((here / "prs.json").read_text()) if (here / "prs.json").exists() else {{}}
        match = next((p for p in prows if p.get("headRefOid") == head), None)
        if match:
            head = match.get("headRefName", head)
    broke = here / "failcompare.json"
    if broke.exists() and raw_head in json.loads(broke.read_text()):
        sys.stderr.write("gh: Not Found (HTTP 404)\\\\n")
        sys.exit(1)
    cf = here / "compare.json"
    by_branch = json.loads(cf.read_text()) if cf.exists() else {{}}
    row = by_branch.get(head) or {{}}
    behind = bool(row.get("behind", False))
    behind_by = int(row.get("behind_by", 3 if behind else 0))
    tip = "a" * 40
    # A behind branch's merge-base is an OLDER commit; a fresh one's IS the tip.
    mb = ("0" * 40) if behind else tip
    print(json.dumps({{"merge_base_commit": {{"sha": mb}}, "base_commit": {{"sha": tip}},
                       "behind_by": behind_by, "ahead_by": 1, "status": "ahead"}}))
else:
    print("")
''')
    gh.chmod(0o755)
    return gh, log


def _pr(num, state="BEHIND", *, draft=False, head="andyholst", repo=None, base="main",
        created="2026-10-01T00:00:00Z", title=None, mergeable=None):
    return {"number": num, "title": title or f"PR {num}", "isDraft": draft,
            "mergeStateStatus": state, "mergeable": mergeable, "headRefName": f"feat/{num}",
            # The LIVE head sha (#3316): a brief written at an older sha must never be reported.
            "headRefOid": f"{num:040d}",
            "headRepositoryOwner": {"login": head}, "createdAt": created, "baseRefName": base}


def _marker_today(num, today="2026-10-14"):
    """A PR this bot already rebased today: `search prs` names it, its COMMENTS carry the marker.

    `gh search prs` has no comment bodies (issue #309), so the search row is only the number and
    the marker comes from `comments_by_pr` — the two-call shape the real CLI has.
    """
    return {"number": num}


def _marker_comments(nums, today="2026-10-14"):
    """The `comments_by_pr` fixture carrying this bot's `rebased` DONE marker for `today`.

    The real marker shape matters: `rebased_today` reads `bot_claims.DONE_RE`, and the old fixture
    wrote `<!-- rebase-bot: <date> -->` (the shape the regex matched), which is exactly what kept
    a claim or a failure counting as a completed rebase (issue #457).
    """
    return {str(n): [{"body": f"rebased. <!-- bot-done: rebase-bot {today}T00:00:00Z rebased -->"}]
            for n in nums}


def test_the_sweep_picks_one_pr_and_states_a_reason_for_every_pass_over(tmp_path):
    gh, _log = _fake_gh(tmp_path, {"search": [], "prs": [
        _pr(1, "CLEAN", created="2026-09-01T00:00:00Z"),
        _pr(2, draft=True, created="2026-09-02T00:00:00Z"),
        _pr(3, "BEHIND", base="release/1", created="2026-09-03T00:00:00Z"),
        _pr(4, "DIRTY", created="2026-09-04T00:00:00Z"),
        _pr(5, "BEHIND", created="2026-09-05T00:00:00Z"),
    ]})
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["action"] == "rebase" and res["pr"] == 4, res
    assert res["head_branch"] == "feat/4" and res["state"] == "DIRTY"
    joined = " | ".join(res["reasons"])
    assert "#1 is CLEAN" in joined and "#2 is a draft" in joined
    assert "#3 targets release/1" in joined


def test_a_pr_rebased_today_but_clean_is_left_alone(tmp_path):
    """Today's marker bounds the daily cap; a CLEAN PR needs nothing either way."""
    gh, log = _fake_gh(tmp_path, {"search": [_marker_today(7)], "comments_by_pr": _marker_comments([7]),
                                  "prs": [
        _pr(7, "CLEAN", created="2026-09-01T00:00:00Z"),
        _pr(8, "BEHIND", created="2026-09-02T00:00:00Z")]})
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["pr"] == 8, res
    assert any("#7 is CLEAN" in r for r in res["reasons"])
    q = [c for c in [json.loads(l) for l in log.read_text().splitlines()] if c[:2] == ["search", "prs"]][0]
    assert "--updated" in q and ">=2026-10-14" in q
    assert "comments" not in q[q.index("--json") + 1].split(","), q   # search has no bodies (#309)


def test_the_daily_cap_stops_the_bot(tmp_path, capsys):
    gh, log = _fake_gh(tmp_path, {"search": [_marker_today(n) for n in range(1, 6)],
                                  "comments_by_pr": _marker_comments(range(1, 6)), "prs": []})
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14")
    assert res["action"] == "cap" and res["pr"] is None
    assert "already rebased 5/5 PRs today" in res["reason"]
    assert not [c for c in [json.loads(l) for l in log.read_text().splitlines()] if c[:2] == ["pr", "list"]]


def test_a_fork_this_bot_cannot_push_to_is_skipped(tmp_path):
    gh, _log = _fake_gh(tmp_path, {"search": [], "prs": [
        _pr(9, "BEHIND", head="stranger", created="2026-09-01T00:00:00Z"),
        _pr(10, "BEHIND", head="andyholst", created="2026-09-02T00:00:00Z")]})
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["pr"] == 10, res
    assert any("not pushable here" in r for r in res["reasons"])


def test_nothing_to_do_is_reported_as_none(tmp_path):
    gh, _log = _fake_gh(tmp_path, {"search": [], "prs": [_pr(1, "CLEAN")]})
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["action"] == "none" and "no open PR needs rebasing" in res["reason"]


# --- aimed dispatch (`--pr <n>`, issue #2446) ---------------------------------------------
# The board-wide sweep can only exercise action=rebase when some PR happens to be behind, so
# #1494's AC2 could never be verified on demand. An aimed run decides only for its target —
# the same invariants, aimed at a safe vehicle.

def test_an_aimed_run_decides_only_for_its_target(tmp_path):
    """The older behind PR is never evaluated when the run is aimed at a younger one."""
    gh, log = _fake_gh(tmp_path, {"search": [], "prs": [
        _pr(1, "BEHIND", created="2026-09-01T00:00:00Z"),
        _pr(42, "BEHIND", created="2026-09-10T00:00:00Z")]})
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst",
                   target=42)
    assert res["action"] == "rebase" and res["pr"] == 42, res
    joined = " | ".join(res["reasons"])
    assert "#1" not in joined and "#1" not in res["reason"], res


def test_an_aimed_run_refuses_an_ineligible_target_by_name(tmp_path):
    """A fresh target is passed over with ITS reason; the board is not consulted instead."""
    gh, _log = _fake_gh(tmp_path, {"search": [], "prs": [
        _pr(1, "BEHIND", created="2026-09-01T00:00:00Z"),
        _pr(42, "CLEAN", created="2026-09-10T00:00:00Z")]})
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst",
                   target=42)
    assert res["action"] == "none" and res["pr"] is None, res
    joined = " | ".join(res["reasons"])
    assert "#42 is CLEAN" in joined and "#1" not in joined, res


def test_an_aimed_run_on_a_closed_target_names_it(tmp_path):
    """A target that is not in the open set answers none, exit-clean, with the target named."""
    gh, _log = _fake_gh(tmp_path, {"search": [], "prs": [_pr(1, "BEHIND")]})
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst",
                   target=42)
    assert res["action"] == "none" and "targeted PR #42 is not open" in res["reason"], res


def test_an_aimed_run_passes_over_a_held_target(tmp_path):
    """The aim does not override bot coexistence: another bot's live claim still holds."""
    gh, _log = _fake_gh(tmp_path, {"search": [], "prs": [_pr(42, "BEHIND")],
                                   "comments_by_pr": {"42": [_claim(bot="fix-bot")]}})
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst",
                   target=42)
    assert res["action"] == "none" and res["pr"] is None, res
    assert any("held by another bot" in r for r in res["reasons"]), res["reasons"]


def _calls(log: Path) -> list[list[str]]:
    return [json.loads(l) for l in log.read_text().splitlines() if l.strip()]


def test_the_sweep_never_asks_search_prs_for_a_field_the_cli_lacks(tmp_path):
    """Issue #309: `gh search prs` has no comment bodies; asking for them is a hard CLI error that
    killed every run. The fake `gh` refuses it like the real CLI, so a regression fails HERE."""

    # Given a repo with a PR the sweep must consider
    gh, log = _fake_gh(tmp_path, {"search": [_marker_today(7)], "comments_by_pr": _marker_comments([7]),
                                  "prs": [_pr(7, "CLEAN", created="2026-09-01T00:00:00Z")]})

    # When the sweep runs
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")

    # Then it completed (no crash) and never asked `search prs` for comment bodies
    assert res["action"] == "none", res
    searches = [c for c in _calls(log) if c[:2] == ["search", "prs"]]
    assert searches, "the search must run"
    assert all("comments" not in c[c.index("--json") + 1].split(",") for c in searches), searches


def test_a_marker_written_today_is_found(tmp_path):
    """The bot's own record for today is read from the PR's COMMENTS, not from the search row."""

    # Given search names PR 7 and its comments carry today's marker
    gh, _log = _fake_gh(tmp_path, {"search": [{"number": 7}],
                                   "comments_by_pr": _marker_comments([7], today="2026-10-14")})

    # When rebased_today runs for that day
    found = rb.rebased_today(str(gh), f"{OWNER}/{NAME}", "2026-10-14")

    # Then PR 7 is reported as already rebased
    assert found == [7], found


def test_a_marker_from_another_day_is_not_counted(tmp_path):
    """Only TODAY's marker counts; an older one must not suppress a legitimate rebase."""

    # Given PR 7's marker is for the PREVIOUS day
    gh, _log = _fake_gh(tmp_path, {"search": [{"number": 7}],
                                   "comments_by_pr": _marker_comments([7], today="2026-10-13")})

    # When rebased_today runs for 2026-10-14
    found = rb.rebased_today(str(gh), f"{OWNER}/{NAME}", "2026-10-14")

    # Then it is not counted
    assert found == [], found


def test_the_sweep_step_fails_loudly_when_the_sweep_fails():
    """Issue #309: the sweep step swallowed a crash as `action=unknown` and a green run, hiding a
    bot that never rebased anything."""

    # Given the rebase-bot workflow
    wf = yaml.safe_load((REPO / ".github/workflows/rebase-bot.yml").read_text())
    step = next(s for s in wf["jobs"]["rebase"]["steps"] if s.get("id") == "drain")

    # When the sweep step's run block is read
    run = step["run"]

    # Then it captures the sweep's exit code and exits non-zero on a failure
    assert "make rebase-bot-sweep" in run
    assert "rc=$?" in run
    assert 'if [ "$rc" != "0" ]' in run, run
    assert "exit 1" in run, run


# ------------------------------------------------------------------------------------- actor
def _scratch_repo(tmp_path: Path):
    """A real repo with a conflicting branch and a bare `fork` remote standing in for the PR head."""
    work = tmp_path / "work"
    remote = tmp_path / "fork.git"
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}

    def git(*args, cwd=work):
        return subprocess.run(["git", *args], cwd=str(cwd), env=env,
                              capture_output=True, text=True, check=True)

    work.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)  # before any push
    git("init", "-q", "-b", "main")
    (work / "shared.txt").write_text("base\n")
    git("add", "-A"); git("commit", "-qm", "base")
    # the PR branch changes the same line as main will
    git("checkout", "-q", "-b", "feat/conflict")
    (work / "shared.txt").write_text("from the PR\n")
    git("add", "-A"); git("commit", "-qm", "the PR's change")
    git("push", "-q", str(remote), "feat/conflict")
    # main moves on the same line
    git("checkout", "-q", "main")
    (work / "shared.txt").write_text("from main\n")
    git("add", "-A"); git("commit", "-qm", "main moves")
    git("push", "-q", str(remote), "main")
    # both remotes point at the same bare repo: `origin` is where main lives, `fork` is the PR's
    # head repository (the actor must publish the branch THERE, not to origin)
    git("remote", "add", "origin", str(remote))
    git("remote", "add", "fork", str(remote))
    git("fetch", "-q", "origin")
    git("checkout", "-q", "main")
    return work, remote, env


def _run_actor(tmp_path, work, env, agent_cmd, dry="", gates="true", pr_state="open/false",
               pr_view_fail=0, retry_sleep="0", own_cmd="true"):
    # A deterministic `gh` (empty body, comments swallowed) is first on PATH: the actor now runs
    # the squash-close re-check (issue #1716), which reads the LIVE PR body via `gh api pull/42`,
    # and the dead-vehicle re-read (issue #1733), which reads `gh pr view --json state,mergedAt`
    # (never `state,merged` — a field gh pr view does not expose, issue #1965).
    ghbin = tmp_path / "ghbin"
    ghbin.mkdir(parents=True, exist_ok=True)
    (ghbin / "body.txt").write_text("")
    (ghbin / "state.txt").write_text(pr_state)
    #: how many `pr view` re-reads fail before one answers (issue #1952's transient-read retry).
    (ghbin / "fail_reads.txt").write_text(str(pr_view_fail))
    comments = ghbin / "comments.log"
    comments.write_text("")
    _gh = ghbin / "gh"
    _gh.write_text(f'''#!{sys.executable}
import pathlib, sys
here = pathlib.Path(__file__).parent
args = sys.argv[1:]
if args and args[0] == "api" and "pulls/" in args[1]:
    sys.stdout.write((here / "body.txt").read_text()); sys.exit(0)
if args and args[0] == "pr" and args[1] == "view":
    # gh pr view rejects an --json field it does not expose; `merged` is NOT one (issue #1965),
    # while `state`/`mergedAt`/`closed`/... ARE. Emulate the real argv error so a regression
    # back to the dead `--json state,merged` spelling reddens this suite instead of passing.
    fields = ""
    try:
        fields = args[args.index("--json") + 1]
    except ValueError:
        pass
    valid = ("state", "mergedAt", "closed", "mergedBy", "mergeCommit", "headRefOid",
             "headRefName", "baseRefName", "baseRefOid", "isCrossRepository", "draft",
             "isDraft", "mergeable", "title", "number", "author", "mergeStateStatus",
             "headRepositoryOwner", "reviewDecision", "statusCheckRollup", "body",
             "additions", "deletions", "changedFiles", "labels")
    requested = [f.strip() for f in fields.split(",") if f.strip()]
    unknown = [f for f in requested if f not in valid]
    if unknown:
        sys.stderr.write('Unknown JSON field: "%s"\\n' % unknown[0])
        sys.exit(1)
    # a transient read fault: fail the first N reads, then answer genuinely (issue #1952).
    fails = pathlib.Path(here / "fail_reads.txt")
    n = int(fails.read_text())
    if n > 0:
        fails.write_text(str(n - 1))
        sys.stderr.write("gh relay dropped the read\\n"); sys.exit(1)
    sys.stdout.write((here / "state.txt").read_text()); sys.exit(0)
if args and args[0] == "pr" and args[1] == "comment":
    # the --body value is `--body <text>`; record it so the test can assert the posted marker.
    try:
        i = args.index("--body")
        (here / "comments.log").open("a").write(args[i + 1] + "\\n")
    except (ValueError, IndexError):
        pass
    sys.exit(0)
sys.exit(0)
''')
    _gh.chmod(0o755)
    return subprocess.run(
        [os.environ.get("BASH", "bash"), str(REPO / "scripts" / "rebase_bot.sh")],
        cwd=str(work), env={**env, "PATH": f"{ghbin}:{os.environ.get('PATH', '')}",
                            "PR": "42", "HEAD_BRANCH": "feat/conflict",
                            "HEAD_REPO": "andyholst", "REPO": f"{OWNER}/{NAME}",
                            "AGENT_CMD": agent_cmd, "OWN_CMD": own_cmd,
                            "GATES": gates, "DRY": dry,
                            "RETRY_SLEEP": retry_sleep},
        capture_output=True, text=True, timeout=180)


def test_a_conflict_is_handed_to_the_agent_and_the_result_is_pushed_to_the_fork(tmp_path):
    """The whole point: a conflicting PR comes back onto main, resolved by the agent, published
    to the PR's own remote — with the lease, and without rerere replaying an old resolution."""
    work, remote, env = _scratch_repo(tmp_path)
    agent = tmp_path / "agent.sh"
    agent.write_text('#!/usr/bin/env bash\nset -e\ncat >/dev/null\n'
                     'printf "from main\\nfrom the PR\\n" > shared.txt\n'
                     'git add shared.txt\n')
    agent.chmod(0o755)

    r = _run_actor(tmp_path, work, env, str(agent))
    assert r.returncode == 0, r.stdout + r.stderr
    # the agent resolved it, both sides survived, and the branch was published to the fork
    assert "from main\nfrom the PR" in (work / "shared.txt").read_text()
    pushed = subprocess.run(["git", "--git-dir", str(remote), "show", "feat/conflict:shared.txt"],
                            capture_output=True, text=True, check=True).stdout
    assert "from main" in pushed and "from the PR" in pushed
    # and it never ran a merge: the branch is rebased, not merged (git's own "merge conflict"
    # message in the log is expected and is why this checks the COMMAND, not the word)
    assert "git merge" not in r.stdout.lower()
    assert "--no-ff" not in r.stdout and "merge --" not in r.stdout


# ---------------------------------------------------------- issue #3258: writable conflict leg
def test_a_published_resolution_is_verified_installed_and_pushed(tmp_path):
    """The agent may publish a verified copy instead of staging it; the caller installs it."""
    work, remote, env = _scratch_repo(tmp_path)
    agent = tmp_path / "agent.sh"
    agent.write_text('#!/usr/bin/env bash\nset -e\ncat >/dev/null\n'
                     'mkdir -p .rebase-resolution\n'
                     'printf "from main\\nfrom the PR\\n" > .rebase-resolution/shared.txt\n')
    agent.chmod(0o755)

    r = _run_actor(tmp_path, work, env, str(agent))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "from main\nfrom the PR" in (work / "shared.txt").read_text()
    pushed = subprocess.run(["git", "--git-dir", str(remote), "show", "feat/conflict:shared.txt"],
                            capture_output=True, text=True, check=True).stdout
    assert "from main" in pushed and "from the PR" in pushed
    assert not (work / ".rebase-resolution").exists(), "the handoff channel was left behind"


def test_an_artifact_with_conflict_markers_is_refused_and_nothing_is_pushed(tmp_path):
    """A full file whose markers survived is not a resolution: fail closed (issue #3258)."""
    work, remote, env = _scratch_repo(tmp_path)
    before = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "feat/conflict"],
                            capture_output=True, text=True, check=True).stdout.strip()
    agent = tmp_path / "agent.sh"
    agent.write_text('#!/usr/bin/env bash\nset -e\ncat >/dev/null\n'
                     'mkdir -p .rebase-resolution\n'
                     'printf "<<<<<<< HEAD\\nfrom main\\n=======\\nfrom the PR\\n'
                     '>>>>>>> feat/conflict\\n" > .rebase-resolution/shared.txt\n')
    agent.chmod(0o755)

    r = _run_actor(tmp_path, work, env, str(agent))
    assert r.returncode != 0
    assert "refusing .rebase-resolution/shared.txt: conflict markers remain" in r.stderr
    after = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "feat/conflict"],
                           capture_output=True, text=True, check=True).stdout.strip()
    assert before == after, "an unverified artifact was pushed"
    assert not (work / ".git" / "rebase-merge").exists()
    assert "shared.txt" in (tmp_path / "ghbin" / "comments.log").read_text()


def test_a_failure_comment_names_the_file_and_the_eacces_line(tmp_path):
    """'did not complete' is not a cause: name the file, git's error and the EACCES (issue #3258)."""
    work, _remote, env = _scratch_repo(tmp_path)
    (work / "hermes-run.scrubbed.log").write_text(
        "[scrub-log] hermes-run.log: 37 line(s), 0 redaction(s)\n"
        "Permission denied: /repo/.hermes-tmp.a172708edf71\n")
    r = _run_actor(tmp_path, work, env, "true")
    assert r.returncode != 0
    body = (tmp_path / "ghbin" / "comments.log").read_text()
    assert "shared.txt" in body
    assert "Permission denied: /repo/.hermes-tmp.a172708edf71" in body
    assert "needs merge" in body


def test_a_restore_leg_cannot_erase_the_failure_cause(tmp_path):
    """MODE=host rewrites hermes-run.scrubbed.log; the agent's cause must survive it (#3258)."""
    work, _remote, env = _scratch_repo(tmp_path)
    (work / "hermes-run.scrubbed.log").write_text(
        "Permission denied: /repo/.git/index.lock\n")
    restore = tmp_path / "restore.sh"
    restore.write_text('#!/usr/bin/env bash\n'
                       'if [ "$1" = MODE=host ]; then printf "restore ok\\n" > hermes-run.scrubbed.log; fi\n')
    restore.chmod(0o755)
    r = _run_actor(tmp_path, work, env, "true", own_cmd=str(restore))
    assert r.returncode != 0
    body = (tmp_path / "ghbin" / "comments.log").read_text()
    assert "/repo/.git/index.lock" in body, body


def test_the_ownership_seam_runs_before_and_after_a_failing_leg(tmp_path):
    """The caller restores the checkout even when the agent leg fails (issue #3258)."""
    work, _remote, env = _scratch_repo(tmp_path)
    r = _run_actor(tmp_path, work, env, "false", own_cmd="printf '[ownership] %s\\n'")
    assert r.returncode != 0
    assert "[ownership] MODE=agent" in r.stdout
    assert "[ownership] MODE=host" in r.stdout
    assert r.stdout.index("[ownership] MODE=agent") < r.stdout.index("[ownership] MODE=host")


def test_the_conflict_leg_wiring_grants_and_restores_checkout_ownership():
    actor = (REPO / "scripts" / "rebase_bot.sh").read_text()
    bots = (REPO / "mk" / "bots.mk").read_text()
    skill = (REPO / ".hermes" / "skills" / "rebase-conflict" / "SKILL.md").read_text()
    assert 'OWN_CMD="${OWN_CMD:-make -f $MK_SNAPSHOT rebase-bot-agent-ownership}"' in actor
    assert 'bash -o pipefail -c "$OWN_CMD MODE=agent"' in actor
    assert 'bash -o pipefail -c "$OWN_CMD MODE=host"' in actor
    assert 'cp -f "$HERMES_LOG_SCRUBBED" "$CONFLICT_LOG"' in actor
    assert 'HERMES_LOG="$OWN_LOG" HERMES_LOG_SCRUBBED="$OWN_SCRUBBED"' in actor
    assert "rebase-bot-agent-ownership:" in bots
    assert "--entrypoint chown" in bots and "agent $$uid:$$gid" in bots
    assert '-u 0:0 -v "$(OWNERSHIP_DIR):/repo" --entrypoint chown' in bots
    assert ".rebase-resolution/<repo-relative-path>" in skill


def test_the_actor_uses_the_lease_never_a_plain_force(tmp_path):
    work, _remote, env = _scratch_repo(tmp_path)
    r = _run_actor(tmp_path, work, env, "true", dry="1", gates="make -n ci-unit")
    out = r.stdout
    assert "rerere.enabled=false" in out, out
    assert "--force-with-lease" in out, out
    assert "--force " not in out and "--force\n" not in out, "a plain --force must never appear"
    assert out.index("make -n ci-unit") < out.index("--force-with-lease"), "gates before the push"


def test_the_actor_refuses_a_merged_pr_before_pushing(tmp_path):
    """A PR merged between the sweep and the push is a dead vehicle (issue #1733): the
    force-with-lease must NOT fire, a `gave-up` reason is posted, and the branch is untouched."""
    work, remote, env = _scratch_repo(tmp_path)
    before = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "feat/conflict"],
                            capture_output=True, text=True, check=True).stdout.strip()
    agent = tmp_path / "agent.sh"
    agent.write_text('#!/usr/bin/env bash\nset -e\ncat >/dev/null\n'
                     'printf "from main\\nfrom the PR\\n" > shared.txt\n'
                     'git add shared.txt\n')
    agent.chmod(0o755)
    # the re-read answers merged=true: the PR is a dead vehicle by the time the push would fire
    r = _run_actor(tmp_path, work, env, str(agent), pr_state="closed/true")
    assert r.returncode != 0, "a merged PR must stop the run"
    assert "--force-with-lease" not in r.stdout, "no push may fire on a merged PR:\n" + r.stdout
    assert "not open at push time" in r.stderr, r.stderr
    # a `gave-up` comment was posted naming the dead vehicle (the comment helper defaults to
    # `gave-up`; see test_a_gave_up_marker_does_not_record_the_day for the marker semantics)
    posts = (tmp_path / "ghbin" / "comments.log").read_text().splitlines()
    assert posts, "a comment must be posted on the merged-PR refusal"
    joined = "\n".join(posts)
    assert "open at push time" in joined, posts
    # the `gave-up` marker is recorded (never `rebased`) — the sweep counts only `gave-up` as done
    assert "bot-done:" in joined and "gave-up" in joined, posts
    after = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "feat/conflict"],
                           capture_output=True, text=True, check=True).stdout.strip()
    assert before == after, "the merged PR's branch must be untouched"


def test_the_actor_refuses_an_unreadable_pr_state(tmp_path):
    """A re-read that returns nothing is NOT a go signal — fail closed, never push (issue #1733)."""
    work, remote, env = _scratch_repo(tmp_path)
    before = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "feat/conflict"],
                            capture_output=True, text=True, check=True).stdout.strip()
    agent = tmp_path / "agent.sh"
    agent.write_text('#!/usr/bin/env bash\nset -e\ncat >/dev/null\n'
                     'printf "from main\\nfrom the PR\\n" > shared.txt\n'
                     'git add shared.txt\n')
    agent.chmod(0o755)
    r = _run_actor(tmp_path, work, env, str(agent), pr_state="")
    assert r.returncode != 0
    assert "--force-with-lease" not in r.stdout
    assert "could not re-read" in r.stderr, r.stderr
    after = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "feat/conflict"],
                           capture_output=True, text=True, check=True).stdout.strip()
    assert before == after, "the branch must be untouched on an unreadable state"


def test_a_transient_push_time_read_fault_is_retried_not_fatal(tmp_path):
    """A single gh relay drop (rc=1) must not redden the run — retry once, then push (issue #1952).

    The #1901 failure: the actor had fully resolved the conflict, then ONE live `gh pr view`
    read returned rc=1 and the whole sweep aborted as a false red. The dead-vehicle guard
    (issue #1733) is about a CONFIRMED merge, not a transient read; a glitch is retried.
    """
    work, remote, env = _scratch_repo(tmp_path)
    before = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "feat/conflict"],
                            capture_output=True, text=True, check=True).stdout.strip()
    agent = tmp_path / "agent.sh"
    agent.write_text('#!/usr/bin/env bash\nset -e\ncat >/dev/null\n'
                     'printf "from main\nfrom the PR\n" > shared.txt\n'
                     'git add shared.txt\n')
    agent.chmod(0o755)
    # the first push-time re-read faults (rc=1); the retry answers open/false genuinely.
    r = _run_actor(tmp_path, work, env, str(agent), pr_view_fail=1)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "retrying" in r.stderr, "the transient fault must be logged as a retry:\n" + r.stderr
    # and the branch was really published — a retry that merely LOOKED green but dropped the push
    # would be a silent data loss, so the proof is the pushed content, not the exit code.
    after = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "feat/conflict"],
                           capture_output=True, text=True, check=True).stdout.strip()
    assert before != after, "the retried push must actually reach the fork"
    pushed = subprocess.run(["git", "--git-dir", str(remote), "show", "feat/conflict:shared.txt"],
                            capture_output=True, text=True, check=True).stdout
    assert "from main" in pushed and "from the PR" in pushed


def test_a_persistent_push_time_read_fault_still_refuses(tmp_path):
    """All retries failing is STILL a dead-vehicle refusal — the retry is hardening, not a
    weakening of the fail-closed guard (issue #1952, the #1602/#1603 discipline)."""
    work, remote, env = _scratch_repo(tmp_path)
    before = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "feat/conflict"],
                            capture_output=True, text=True, check=True).stdout.strip()
    agent = tmp_path / "agent.sh"
    agent.write_text('#!/usr/bin/env bash\nset -e\ncat >/dev/null\n'
                     'printf "from main\nfrom the PR\n" > shared.txt\n'
                     'git add shared.txt\n')
    agent.chmod(0o755)
    # the read keeps faulting through all 3 attempts
    r = _run_actor(tmp_path, work, env, str(agent), pr_view_fail=10)
    assert r.returncode != 0
    assert "--force-with-lease" not in r.stdout
    assert "could not re-read" in r.stderr
    after = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "feat/conflict"],
                           capture_output=True, text=True, check=True).stdout.strip()
    assert before == after, "a genuinely unreadable PR must never be force-pushed"


def test_a_permanent_read_argument_error_is_attributed_and_still_refuses(tmp_path):
    """The #1965 root cause: `--json state,merged` requests a field gh pr view does NOT expose,
    so it fails rc=1 on EVERY call — a PERMANENT argument error, not a transient relay drop. The
    fake gh must faithfully reproduce that (Unknown JSON field + rc=1) so the shipped invocation
    is proven against the real facade, and a regression back to the dead spelling reddens the
    whole actor suite instead of silently passing.

    The fake gh validates the field list exactly like the real CLI; driving it with the dead
    argv proves the harness catches the defect class, and the actor's green transient-retry test
    proves the corrected `state,mergedAt` spelling is what the shipped script sends.
    """

    # 1. the standalone fake gh (a copy of the harness stub with NO transient-fault branch)
    #    rejects the dead field list exactly as real gh does (issue #1965)
    ghbin = tmp_path / "ghbin"
    ghbin.mkdir(parents=True, exist_ok=True)
    (ghbin / "state.txt").write_text("open/false")
    _gh = ghbin / "gh"
    _gh.write_text('''#!{exe}
import pathlib, sys
here = pathlib.Path(__file__).parent
args = sys.argv[1:]
if args and args[0] == "pr" and args[1] == "view":
    fields = ""
    try:
        fields = args[args.index("--json") + 1]
    except ValueError:
        pass
    valid = ("state", "mergedAt", "closed", "mergedBy", "mergeCommit", "headRefOid",
             "headRefName", "baseRefName", "baseRefOid", "isCrossRepository", "draft",
             "isDraft", "mergeable", "title", "number", "author", "mergeStateStatus",
             "headRepositoryOwner", "reviewDecision", "statusCheckRollup", "body",
             "additions", "deletions", "changedFiles", "labels")
    requested = [f.strip() for f in fields.split(",") if f.strip()]
    unknown = [f for f in requested if f not in valid]
    if unknown:
        sys.stderr.write('Unknown JSON field: "' + unknown[0] + '"\\n')
        sys.exit(1)
    sys.stdout.write((here / "state.txt").read_text()); sys.exit(0)
sys.exit(0)
'''.format(exe=sys.executable))
    _gh.chmod(0o755)
    dead = subprocess.run([str(_gh), "pr", "view", "42", "--repo", "asimov-agent/llgenie",
                           "--json", "state,merged", "--jq",
                           '.state + "/" + (.merged|tostring)'],
                          capture_output=True, text=True)
    assert dead.returncode != 0, "the dead field list must be rejected"
    assert "Unknown JSON field" in dead.stderr, dead.stderr
    live = subprocess.run([str(_gh), "pr", "view", "42", "--repo", "asimov-agent/llgenie",
                           "--json", "state,mergedAt", "--jq",
                           '(.state|ascii_downcase) + "/" + ((.mergedAt != null)|tostring)'],
                          capture_output=True, text=True)
    assert live.returncode == 0 and live.stdout.strip() == "open/false", live.stdout + live.stderr


def test_a_fork_fetch_object_fault_is_a_named_skip_not_a_wrong_branch_rebase(tmp_path):
    """A fetch object-write fault (the #1926 `.git/objects` class) must stop THIS PR with a named
    error and leave the tree where it started — never cascade onto a rebase of the wrong branch
    (issue #1952). The old code had no `set -e` on the fetch, so the fault slipped past, the
    checkout failed on a ref that never arrived, and the actor rebased WHATEVER was checked out."""
    work, remote, env = _scratch_repo(tmp_path)
    before = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "feat/conflict"],
                            capture_output=True, text=True, check=True).stdout.strip()
    # point the fork remote at a broken URL so the fetch cannot obtain the head object
    subprocess.run(["git", "-C", str(work), "remote", "set-url", "fork", "/nonexistent/fork.git"],
                   check=True)
    r = _run_actor(tmp_path, work, env, "true")
    assert r.returncode != 0, "a fetch that cannot get the head must be a red, not a silent pass"
    assert "--force-with-lease" not in r.stdout, "no push may fire on an unfetched head"
    # the NEXT branch must not have been rebased: the tree is still where it started
    assert "refusing to rebase a different branch" not in r.stderr  # never even reached the checkout guard
    assert "could not fetch fork/feat/conflict" in r.stderr, r.stderr
    after = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "feat/conflict"],
                           capture_output=True, text=True, check=True).stdout.strip()
    assert before == after, "the unreachable fork's branch must be untouched"
    # a named `gave-up` comment was posted, so the sweep can count this PR and continue the others
    posts = (tmp_path / "ghbin" / "comments.log").read_text().splitlines()
    assert posts and "could not fetch" in " ".join(posts), posts


def test_a_failing_agent_stops_the_run_without_pushing(tmp_path):
    work, remote, env = _scratch_repo(tmp_path)
    before = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "feat/conflict"],
                            capture_output=True, text=True, check=True).stdout.strip()
    r = _run_actor(tmp_path, work, env, "false")
    assert r.returncode != 0
    after = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "feat/conflict"],
                           capture_output=True, text=True, check=True).stdout.strip()
    assert before == after, "a failed resolution must not publish anything"

    # And the tree is left with NO stopped rebase: the next `make` in the same run has to parse
    # Makefile, which is exactly the file a failed conflict can leave broken (issues #460/#462).
    mid_rebase = subprocess.run(["git", "-C", str(work), "rev-parse", "-q", "--verify", "REBASE_HEAD"],
                                capture_output=True, text=True)
    assert mid_rebase.returncode != 0, "a failed rebase was left half-done for the next step"
    assert not (work / ".git" / "rebase-merge").exists()
    assert not (work / ".git" / "rebase-apply").exists()


def test_it_does_not_rebase_while_the_pr_has_checks_in_flight(tmp_path):
    """A rebase would cancel the very run that is deciding the PR (and can race the fix-bot)."""
    gh, _log = _fake_gh(tmp_path, {"search": [], "checks_by_pr": {"1": ["PENDING"]},
                                   "prs": [_pr(1, "BEHIND", created="2026-09-01T00:00:00Z"),
                                           _pr(2, "BEHIND", created="2026-09-02T00:00:00Z")]})
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["pr"] == 2, res
    assert any("checks in flight" in r for r in res["reasons"])
    assert res["deferred"] == [1] and res["deferred_inflight"] == [1], res


def _stamp(minutes_ago: int) -> str:
    ts = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=minutes_ago)
    return ts.strftime("%Y-%m-%dT%H:%M:%SZ")


def _claim(bot="fix-bot", when=None, work="fix"):
    when = when or _stamp(5)
    body = "<!-- bot-claim: " + bot + " " + when + " " + work + " -->\n`" + bot + "` is " + work + "ing this now."
    return {"body": body, "createdAt": when, "author": {"login": "github-actions[bot]"}}

def _done(bot="fixer", when=None, what="repaired"):
    when = when or _stamp(1)
    return {"body": "<!-- bot-done: " + bot + " " + when + " " + what + " -->", "createdAt": when,
            "author": {"login": "github-actions[bot]"}}


def test_a_plain_comment_does_not_hold_a_pr_that_is_behind(tmp_path):
    """A status note is not a claim. A PR behind main is rebased anyway."""

    # Given a PR that is BEHIND, carrying a person's recent note and no claim marker
    note = {"body": "Local gate: make test-unit passed.", "createdAt": _stamp(90),
            "author": {"login": "andyholst"}}
    gh, _log = _fake_gh(tmp_path, {"prs": [_pr(498, "BEHIND", head="andyholst",
                                               created="2026-09-07T00:00:00Z")],
                                   "comments_by_pr": {"498": [note]}})

    # When  the sweep runs
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")

    # Then  the note does not hold it, and it is selected for rebase
    assert res["action"] == "rebase" and res["pr"] == 498, res
    assert not any("held by another bot" in r for r in res["reasons"]), res["reasons"]


def test_an_armed_green_head_is_not_rebased_out_from_under_the_merger(tmp_path):
    """#2101's AC7, enforced in the sweep: `#2069` @ `cc72588c` was armed and 16/16 green.

    The rebase lane force-pushed it to `fbbc29a6` at `04:02:38Z`, discarding a verified green tree
    and re-running the whole matrix — so recovering a missed merge cost MORE CI than the merge. A
    rebase is only owed by a branch that cannot merge as it stands; an armed green head belongs to
    the merger.
    """
    gh, _log = _fake_gh(tmp_path, {
        "search": [],
        "prs": [_pr(61, "BEHIND", created="2026-09-01T00:00:00Z")],
        "checks_by_pr": {"61": ["SUCCESS"]},
        "armed_by_pr": {"61": {"enabledBy": {"login": "andyholst"}, "mergeMethod": "SQUASH"}},
        "mergeable_by_pr": {"61": "MERGEABLE"},
    })
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["action"] == "none", res
    joined = " | ".join(res["reasons"])
    assert "ARMED for auto-merge" in joined and "issue #2101" in joined, joined


def test_an_unarmed_behind_head_is_still_rebased(tmp_path):
    """The negative control: disarming (or never arming) restores the normal rebase."""
    gh, _log = _fake_gh(tmp_path, {
        "search": [],
        "prs": [_pr(62, "BEHIND", created="2026-09-01T00:00:00Z")],
        "checks_by_pr": {"62": ["SUCCESS"]},
        "armed_by_pr": {},                      # never armed
    })
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["action"] == "rebase" and res["pr"] == 62, res


def test_an_armed_but_red_head_is_still_available_to_the_rebase(tmp_path):
    """An armed head that is NOT green is not a finished merge: only a settled green head is held."""
    gh, _log = _fake_gh(tmp_path, {
        "search": [],
        "prs": [_pr(63, "DIRTY", created="2026-09-01T00:00:00Z")],
        "checks_by_pr": {"63": ["FAILURE"]},
        "armed_by_pr": {"63": {"enabledBy": {"login": "andyholst"}}},
    })
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["action"] == "rebase" and res["pr"] == 63, res


def test_a_pr_the_other_bot_has_claimed_is_left_alone(tmp_path):
    """Issue #285: a fix-bot repair posts a claim; while it is fresh this bot must stand down, or
    the two of them rewrite the same branch."""
    gh, _log = _fake_gh(tmp_path, {"prs": [_pr(7, head=OWNER, created="2026-09-07T00:00:00Z")],
                                   "comments_by_pr": {"7": [_claim()]}})
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["action"] == "none", res
    assert any("held by another bot" in r for r in res["reasons"]), res["reasons"]


def test_a_released_claim_does_not_hold_the_pr(tmp_path):
    """A `done` marker releases it - green or exhausted, the repair has ended."""
    gh, _log = _fake_gh(tmp_path, {"prs": [_pr(7, "DIRTY", head=OWNER, created="2026-09-07T00:00:00Z")],
                                   "comments_by_pr": {"7": [_claim(), _done()]}})
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["action"] == "rebase" and res["pr"] == 7, res


def test_a_stale_claim_does_not_hold_the_pr(tmp_path):
    """A crashed repair must not freeze a PR: past PR_CLAIM_TTL the claim locks nothing."""
    stale = _claim(when=_stamp(5 * 60))          # 5 hours old
    gh, _log = _fake_gh(tmp_path, {"prs": [_pr(7, "DIRTY", head=OWNER, created="2026-09-07T00:00:00Z")],
                                   "comments_by_pr": {"7": [stale]}})
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["action"] == "rebase" and res["pr"] == 7, res


def test_the_decision_step_claims_the_pr_IT_picked(tmp_path):
    """Issue #279: this bot force-pushes the PR's branch, and the fix-bot writes to it too - so the
    claim has to be posted by the step that DECIDES, before the actor touches anything."""
    gh, log = _fake_gh(tmp_path, {"prs": [_pr(7, "DIRTY", head=OWNER, created="2026-09-07T00:00:00Z")]})
    rb.main(["--gh", str(gh), "--repo", f"{OWNER}/llgenie", "--today", "2026-10-14"])
    calls = log.read_text().splitlines()
    claim = [c for c in calls if '"pr", "comment"' in c and "bot-claim" in c]
    assert len(claim) == 1, calls
    assert '"7"' in claim[0] and "rebase-bot" in claim[0], claim[0]


def test_the_decision_step_claims_nothing_when_nothing_is_picked(tmp_path):
    gh, log = _fake_gh(tmp_path, {"prs": [_pr(1, "CLEAN", head=OWNER)]})
    rb.main(["--gh", str(gh), "--repo", f"{OWNER}/llgenie", "--today", "2026-10-14"])
    assert not [c for c in log.read_text().splitlines() if '"pr", "comment"' in c], log.read_text()


def test_a_red_pr_that_is_only_behind_is_left_to_the_fix_bot(tmp_path):
    """Division of labour (narrowed, #2071 half B): a red PR that is NOT measured behind — and
    whose red is a real failing test, not the staleness gate — stays the fix-bot's; only a
    measured-behind PR whose only red is staleness is taken here. The conflicted one is taken
    even when red, since the rebase is the precondition."""
    gh, _log = _fake_gh(tmp_path, {"search": [], "checks_by_pr": {"1": ["FAILURE"], "2": ["FAILURE"]},
                                   "prs": [_pr(1, "BEHIND", created="2026-09-01T00:00:00Z"),
                                           _pr(2, "DIRTY", created="2026-09-02T00:00:00Z")]})
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    # PR 1 is BEHIND but with no measurement backing it, so `not measured_behind` keeps it the
    # fix-bot's; the conflicted one is taken even though it is red: the rebase is the precondition
    assert res["pr"] == 2, res
    assert any("the fix-bot owns that" in r for r in res["reasons"])


# ------------------------------------- the DIRECT staleness measurement (issue #2071)


def test_a_blocked_mergeable_pr_that_is_behind_is_rebased_not_none(tmp_path):
    """THE measured shape of #2071: BLOCKED + MERGEABLE + genuinely behind ⇒ REBASE.

    GitHub reports `mergeStateStatus=BLOCKED` (a review pending / a check failing) for a branch
    that is also behind main, so the state-only read classified it `NONE` and the one automatic
    rebase passed over exactly the PR that needed it. Measured 2026-11-08: all six open PRs were
    `BLOCKED` + `MERGEABLE` + behind, and a live dispatch reported `rebased: 0`.
    """
    gh, log = _fake_gh(tmp_path, {
        "search": [],
        "prs": [_pr(51, "BLOCKED", created="2026-09-01T00:00:00Z", mergeable="MERGEABLE")],
        "behind_by_branch": {"feat/51": {"behind": True}},
    })
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["action"] == "rebase" and res["pr"] == 51, res
    # the row still reads BLOCKED — we did not fake a state string to make it work
    assert rb.outcome("BLOCKED", mergeable="MERGEABLE") is rb.NONE, (
        "the state-only classification is unchanged; only the measurement adds the answer")
    assert rb.outcome("BLOCKED", mergeable="MERGEABLE", behind=True) is rb.REBASE
    assert rb.outcome("BLOCKED", mergeable="MERGEABLE", behind=False) is rb.NONE
    # and it measured via the compare endpoint, naming main and the PR head
    asked = [json.loads(line) for line in log.read_text().splitlines()]
    compares = [a for a in asked if a[:1] == ["api"]]
    assert compares, asked
    assert compares[0][1].endswith("/compare/main...feat/51"), compares[0]


def test_the_report_names_that_a_pr_was_measured_behind(tmp_path):
    """`rebased: 0` must not be printable while a genuinely-behind PR was passed over (AC5)."""
    gh, _log = _fake_gh(tmp_path, {
        "search": [],
        "prs": [_pr(51, "BLOCKED", created="2026-09-01T00:00:00Z", mergeable="MERGEABLE")],
        "behind_by_branch": {"feat/51": {"behind": True}},
    })
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res.get("behind") is True, res
    assert "measured behind" in res["reason"], res["reason"]
    assert any("MEASURED behind main" in r for r in res["reasons"]), res["reasons"]


def test_a_fresh_pr_is_reported_as_measured_not_behind(tmp_path):
    """The negative side: a BLOCKED PR that is NOT behind is passed over, and says why."""
    gh, _log = _fake_gh(tmp_path, {
        "search": [],
        "prs": [_pr(52, "BLOCKED", created="2026-09-01T00:00:00Z", mergeable="MERGEABLE")],
        "behind_by_branch": {"feat/52": {"behind": False}},
    })
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["action"] == "none", res
    assert any("NOT behind" in r for r in res["reasons"]), res["reasons"]


def test_checks_in_flight_still_skip_a_pr_that_is_behind(tmp_path):
    """The cancel guard is NOT weakened by the new measurement (AC3, issue #2071/#1102).

    A rebase force-pushes, which cancels the run that is deciding the PR — that stays true no
    matter how confidently we know the branch is behind.
    """
    gh, _log = _fake_gh(tmp_path, {
        "search": [],
        "prs": [_pr(53, "BLOCKED", created="2026-09-01T00:00:00Z", mergeable="MERGEABLE")],
        "behind_by_branch": {"feat/53": {"behind": True}},
        "checks_by_pr": {"53": ["IN_PROGRESS"]},
    })
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["action"] == "none", res
    assert any("checks in flight" in r for r in res["reasons"]), res["reasons"]
    assert res["deferred"] == [53] and res["deferred_inflight"] == [53], res


# --- #3257: an in-flight pass-over is a DEFERRAL with a name and a durable follow-up ----------


def test_an_inflight_deferral_is_named_marked_and_reselected_when_checks_settle(
        tmp_path, capsys, monkeypatch):
    """The exact #3257 shape: IN_PROGRESS → `deferred=#` + PR marker; green → selected.

    The second decision re-measures the live branch (the `compare` call in the fake-gh log), so
    no push is ever decided from the stale state that was passed over.
    """
    monkeypatch.setenv("GITHUB_RUN_ID", "46224590787")
    gh, log = _fake_gh(tmp_path, {
        "search": [],
        "prs": [_pr(3251, "BEHIND", created="2026-11-29T04:20:00Z")],
        "checks_by_pr": {"3251": ["IN_PROGRESS"]},
        "behind_by_branch": {"feat/3251": {"behind": True}},
    })
    rc = rb.main(["--gh", str(gh), "--repo", f"{OWNER}/{NAME}", "--today", "2026-10-14",
                  "--own-fork", "andyholst", "--unknown-delay", "0"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "deferred=#3251" in out.splitlines()
    assert any("[rebase-bot] pass-over: #3251 has checks in flight" in line
               and "deferred to the next run" in line for line in out.splitlines()), out

    calls = [json.loads(line) for line in log.read_text().splitlines()]
    comments = [c for c in calls if c[:2] == ["pr", "comment"] and c[2] == "3251"]
    assert len(comments) == 1, calls
    body = comments[0][comments[0].index("--body") + 1]
    assert "<!-- bot-defer: rebase-bot " in body and "run=46224590787" in body
    assert "re-measures the live head" in body
    # The deferral marker is NOT a claim: it must not hold the PR against another bot.
    comment = {"body": body, "createdAt": _stamp(1), "author": {"login": "github-actions[bot]"}}
    assert rb.bot_claims.occupied([comment], "fix-bot", is_live=lambda _rid: True) is None

    # When the checks settle, the NEXT decision takes it — and measures the live head again.
    (tmp_path / "checks.json").write_text(json.dumps({"3251": ["SUCCESS"]}))
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["action"] == "rebase" and res["pr"] == 3251, res
    assert res["deferred"] == [] and res["deferred_inflight"] == [], res
    compares = [c for c in [json.loads(l) for l in log.read_text().splitlines()]
                if c[:1] == ["api"] and "compare/main...feat/3251" in c[1]]
    assert len(compares) >= 2, compares


def test_a_deferral_marker_is_not_reposted_by_the_same_run(tmp_path, capsys, monkeypatch):
    """One marker per run per PR: the drain loop re-asks, but does not spam the thread."""
    monkeypatch.setenv("GITHUB_RUN_ID", "46224590787")
    marker = rb.bot_claims.defer_comment(rb.bot_claims.REBASER,
                                         dt.datetime(2026, 11, 29, 4, 40, tzinfo=dt.timezone.utc),
                                         "rebase", "checks are in flight on #3251", "46224590787")
    gh, log = _fake_gh(tmp_path, {
        "search": [], "prs": [_pr(3251, "BEHIND")],
        "checks_by_pr": {"3251": ["IN_PROGRESS"]},
        "comments_by_pr": {"3251": [{"body": marker, "createdAt": _stamp(1),
                                     "author": {"login": "github-actions[bot]"}}]},
    })
    rc = rb.main(["--gh", str(gh), "--repo", f"{OWNER}/{NAME}", "--today", "2026-10-14",
                  "--own-fork", "andyholst"])
    assert rc == 0 and "deferred=#3251" in capsys.readouterr().out.splitlines()
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert not [c for c in calls if c[:2] == ["pr", "comment"]], calls


def test_a_kanban_run_token_dedupes_a_deferral_marker(tmp_path, capsys, monkeypatch):
    """#3358: the widened defer token must be deduped as a token, not coerced to int().

    RED at b6b404309: defer_comment() rejects the kanban id, and the sweep's int() comparison
    would crash on a marker that did carry one. GREEN after: the rebase sweep re-reads the live
    head without posting a second marker.
    """
    token = "t_8d737592"
    monkeypatch.setenv("GITHUB_RUN_ID", token)
    marker = rb.bot_claims.defer_comment(rb.bot_claims.REBASER,
                                         dt.datetime(2026, 11, 29, 4, 40, tzinfo=dt.timezone.utc),
                                         "rebase", "checks are in flight on #3251", token)
    assert f"run={token}" in marker
    gh, log = _fake_gh(tmp_path, {
        "search": [], "prs": [_pr(3251, "BEHIND")],
        "checks_by_pr": {"3251": ["IN_PROGRESS"]},
        "comments_by_pr": {"3251": [{"body": marker, "createdAt": _stamp(1),
                                     "author": {"login": "github-actions[bot]"}}]},
    })
    rc = rb.main(["--gh", str(gh), "--repo", f"{OWNER}/{NAME}", "--today", "2026-10-14",
                  "--own-fork", "andyholst"])
    assert rc == 0 and "deferred=#3251" in capsys.readouterr().out.splitlines()
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert not [c for c in calls if c[:2] == ["pr", "comment"]], calls


def test_a_fresh_pr_is_never_deferred(tmp_path, capsys, monkeypatch):
    """Negative control: only the check-in-flight PR gets a deferral line and a marker."""
    monkeypatch.setenv("GITHUB_RUN_ID", "46224590787")
    gh, log = _fake_gh(tmp_path, {
        "search": [],
        "prs": [_pr(70, "CLEAN", created="2026-11-28T00:00:00Z"),
                _pr(71, "BEHIND", created="2026-11-29T00:00:00Z")],
        "checks_by_pr": {"71": ["IN_PROGRESS"]},
    })
    rc = rb.main(["--gh", str(gh), "--repo", f"{OWNER}/{NAME}", "--today", "2026-10-14",
                  "--own-fork", "andyholst"])
    out = capsys.readouterr().out
    assert rc == 0 and "deferred=#70" not in out
    assert "deferred=#71" in out.splitlines()
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    marked = [c[2] for c in calls if c[:2] == ["pr", "comment"]]
    assert marked == ["71"], calls


def test_a_behind_pr_whose_only_red_is_the_staleness_gate_is_taken_not_deferred(tmp_path):
    """Half B (#2071): the fix-bot owns RED, but it cannot repair branch lineage.

    Measured: fix-bot held claims on the six stale PRs, re-ran `success`, and never cleared
    `check-pr-base` — the red WAS the staleness gate. The narrow keeps a genuinely-red PR (a
    failing test) with the fix-bot, but a measured-behind one is this bot's, because the rebase
    is the precondition for the gate that is red.
    """
    gh, _log = _fake_gh(tmp_path, {
        "search": [],
        "prs": [_pr(54, "BLOCKED", created="2026-09-01T00:00:00Z", mergeable="MERGEABLE")],
        "behind_by_branch": {"feat/54": {"behind": True}},
        "checks_by_pr": {"54": ["FAILURE"]},       # red — and the red is check-pr-base
    })
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["action"] == "rebase" and res["pr"] == 54, res
    assert not any("the fix-bot owns that" in r for r in res["reasons"]), res["reasons"]


def test_a_red_pr_that_is_behind_but_not_measured_behind_still_belongs_to_the_fix_bot(tmp_path):
    """The other side of the narrow: red + BEHIND + measured FRESH stays the fix-bot's."""
    gh, _log = _fake_gh(tmp_path, {
        "search": [],
        "prs": [_pr(55, "BEHIND", created="2026-09-01T00:00:00Z")],
        "behind_by_branch": {"feat/55": {"behind": False}},
        "checks_by_pr": {"55": ["FAILURE"]},
    })
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["action"] == "none", res
    assert any("the fix-bot owns that" in r for r in res["reasons"]), res["reasons"]


def test_an_unreadable_compare_is_never_read_as_not_behind(tmp_path):
    """A failed read is not a decision (issue #801): it must not be silently "fresh"."""
    gh, _log = _fake_gh(tmp_path, {
        "search": [],
        "prs": [_pr(56, "BLOCKED", created="2026-09-01T00:00:00Z", mergeable="MERGEABLE")],
        "fail_compare_for": ["feat/56"],
    })
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["action"] != "rebase", res
    assert any("could not be measured" in r for r in res["reasons"]), res["reasons"]


def test_staleness_from_compare_is_the_check_pr_base_definition():
    """The sweep and `check-pr-base` share ONE definition, so they cannot drift (#2071)."""
    from scripts import check_pr_base as cpb
    tip = "a" * 40
    older = "0" * 40
    # merge-base == base tip ⇒ fresh
    assert cpb.staleness_from_compare(
        {"merge_base_commit": {"sha": tip}, "base_commit": {"sha": tip}, "behind_by": 0}) is False
    # merge-base != base tip ⇒ behind (the #845 definition the gate enforces)
    assert cpb.staleness_from_compare(
        {"merge_base_commit": {"sha": older}, "base_commit": {"sha": tip}, "behind_by": 4}) is True
    # an older payload shape with only behind_by still answers
    assert cpb.staleness_from_compare({"behind_by": 2}) is True
    assert cpb.staleness_from_compare({"behind_by": 0}) is False
    # and it agrees with the gate's own verdict function on the same git facts
    assert cpb.staleness_from_compare({}) is False


def test_a_blocked_pr_is_still_rebased_when_its_mergeable_is_conflicting(tmp_path):
    """A genuine conflict is a rebase even when `mergeStateStatus` reads BLOCKED (issue #1566).

    GitHub reports `mergeStateStatus=BLOCKED` for a PR whose required review is pending even while
    its branch sits in a real merge conflict (`mergeable: CONFLICTING`). Reading the state alone
    left that PR `NONE` and the sweep passed over the exact rebase it exists to do — the #536 class.
    """
    gh, log = _fake_gh(tmp_path, {"search": [],
                                  "prs": [_pr(42, "BLOCKED", created="2026-09-01T00:00:00Z",
                                              mergeable="CONFLICTING")]})
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    assert res["action"] == "rebase" and res["pr"] == 42, res
    assert res["state"] == "BLOCKED", res
    # it must have asked for `mergeable` in the pr-list read (the field is requested)
    asked = [json.loads(line) for line in log.read_text().splitlines()]
    merged_fields = [a for a in asked if a[:2] == ["pr", "list"]]
    assert merged_fields and "mergeable" in merged_fields[0][merged_fields[0].index("--json") + 1], asked


# --------------------------------------------------- an UNKNOWN merge state (issue #453)


def test_an_unknown_state_is_re_resolved_and_the_pr_is_taken(tmp_path):
    """GitHub's lazy mergeability must be re-asked, not read as "needs nothing"."""

    # Given an open PR the list reports as UNKNOWN, whose own read resolves to DIRTY
    gh, log = _fake_gh(tmp_path, {"search": [], "prs": [_pr(9, "UNKNOWN")],
                                  "states_by_pr": {"9": ["UNKNOWN", "DIRTY"]}})

    # When the sweep runs
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst",
                   unknown_delay=0)

    # Then it re-asked that PR and took it with the resolved state
    assert res["action"] == "rebase" and res["pr"] == 9, res
    assert res["state"] == "DIRTY"
    assert res["deferred"] == []
    asked = [json.loads(line) for line in log.read_text().splitlines()]
    assert any(a[:2] == ["pr", "view"] and "--json" in a for a in asked), asked


def test_a_pr_that_stays_unknown_is_deferred_not_ignored(tmp_path):
    """A PR that never resolves is named as deferred — never filed as "no rebase needed"."""

    # Given an open PR whose own read keeps reporting UNKNOWN
    gh, _log = _fake_gh(tmp_path, {"search": [], "prs": [_pr(9, "UNKNOWN")]})

    # When the sweep runs with a bounded number of re-queries
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst",
                   unknown_attempts=2, unknown_delay=0)

    # Then nothing is picked, and the PR is reported as deferred with the next-run retry
    assert res["action"] == "none", res
    assert res["deferred"] == [9]
    joined = " | ".join(res["reasons"])
    assert "#9 has no computed merge state (UNKNOWN)" in joined
    assert "deferred to the next run" in joined


def test_the_rebase_step_exports_gh_token(tmp_path):
    """The step that posts the outcome comment (and its done marker) carries GH_TOKEN."""

    # Given the rebase bot's workflow file
    wf = yaml.safe_load((REPO / ".github" / "workflows" / "rebase-bot.yml").read_text())
    steps = wf["jobs"]["rebase"]["steps"]

    # When the step that runs the actor is found
    actor = next(s for s in steps if str(s.get("name", "")).startswith("Rebase every eligible PR"))

    # Then it exports the job token, so `gh pr comment` can post the done marker
    assert actor["env"]["GH_TOKEN"] == "${{ github.token }}"
    assert "make rebase-bot" in actor["run"]


def test_the_cli_passes_the_unknown_state_bounds(tmp_path, capsys):
    """The dispatcher can tighten the re-query bound (the workflow keeps the default)."""

    # Given a PR that stays UNKNOWN and an explicit bound on the command line
    gh, _log = _fake_gh(tmp_path, {"search": [], "prs": [_pr(9, "UNKNOWN")]})

    # When the CLI runs with one attempt and no delay
    rc = rb.main(["--gh", str(gh), "--repo", f"{OWNER}/{NAME}", "--today", "2026-10-14",
                  "--own-fork", "andyholst", "--unknown-attempts", "1", "--unknown-delay", "0"])

    # Then it exits 0, reports the deferral, and files no rebase
    out = capsys.readouterr().out
    assert rc == 0
    assert "action=none" in out
    assert "deferred to the next run" in out


# ------------------------------------ "already rebased today" reads the DONE marker (issue #457)


def _claim_body(today="2026-10-14"):
    """The claim the sweep itself posts before a rebase starts."""
    return (f"<!-- bot-claim: rebase-bot {today}T06:22:00Z rebase ttl=30m run=123 -->\n"
            "`rebase-bot` is rebaseing this now. Other bots: leave it alone for the next 30 minutes.")


def _done_body(kind, today="2026-10-14"):
    return f"an outcome. <!-- bot-done: rebase-bot {today}T06:30:00Z {kind} -->"


def test_a_claim_is_not_a_rebase_record(tmp_path):
    """The bot's own claim must not count as a completed rebase for the day."""

    # Given a DIRTY PR whose only bot comment is the claim it posted before starting
    gh, _log = _fake_gh(tmp_path, {"search": [_marker_today(9)],
                                   "comments_by_pr": {"9": [{"body": _claim_body()}]},
                                   "prs": [_pr(9, "DIRTY")]})

    # When the sweep runs
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst",
                   unknown_delay=0)

    # Then the claim is not the record, and the PR is picked again
    assert res["action"] == "rebase" and res["pr"] == 9, res
    assert "already rebased today" not in " | ".join(res["reasons"])


def test_a_rebased_done_marker_is_the_days_record(tmp_path):
    """A `rebased` DONE marker dated today is the daily-cap record (not a bar to a needed rebase)."""

    # Given a PR whose thread carries today's `rebased` marker, and it is behind again
    gh, _log = _fake_gh(tmp_path, {"search": [_marker_today(7)],
                                   "comments_by_pr": {"7": [{"body": _done_body("rebased")}]},
                                   "prs": [_pr(7, "BEHIND")]})

    # When the record is read and the sweep runs
    done = rb.rebased_today(str(gh), f"{OWNER}/{NAME}", "2026-10-14")
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst",
                   unknown_delay=0)

    # Then the marker counts for the cap, and the re-dirtied PR is still picked
    assert done == [7]
    assert res["action"] == "rebase" and res["pr"] == 7, res


def test_a_gave_up_marker_does_not_record_the_day(tmp_path):
    """A failed attempt records `gave-up`, so the PR stays eligible for a retry today."""

    # Given a PR whose thread carries today's `gave-up` marker
    gh, _log = _fake_gh(tmp_path, {"search": [_marker_today(9)],
                                   "comments_by_pr": {"9": [{"body": _done_body("gave-up")}]},
                                   "prs": [_pr(9, "DIRTY")]})

    # When the sweep runs
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst",
                   unknown_delay=0)

    # Then the failure is not the record, and the PR is picked
    assert res["action"] == "rebase" and res["pr"] == 9, res


def test_the_actor_records_rebased_only_on_success():
    """The script writes kind `rebased` on the push path and `gave-up` on every failure path."""

    # Given the rebase actor's shell script
    script = (REPO / "scripts" / "rebase_bot.sh").read_text()

    # When its comment helper and its outcome lines are read
    # Then the helper defaults to gave-up, and the success call passes rebased explicitly
    assert 'local kind="${2:-gave-up}"' in script
    success = [l for l in script.splitlines() if l.startswith('comment "$OUTCOME')]
    assert success and success[0].rstrip().endswith(" rebased")

    # And no failure path claims to have rebased
    failures = [l for l in script.splitlines()
                if l.lstrip().startswith("comment \"The rebase bot")]
    assert failures, "the failure paths should comment"
    assert not any(l.rstrip().endswith(" rebased") for l in failures)


# --------------------------- the conflict agent is reachable mid-rebase (issue #460)


def test_the_agent_is_invoked_through_a_pre_checkout_makefile_snapshot():
    """A conflicted Makefile must not stop `make` from reaching the agent."""

    # Given the rebase actor's shell script
    script = (REPO / "scripts" / "rebase_bot.sh").read_text()

    # When the snapshot and the command that uses it are located
    snap = script.index('MK_SNAPSHOT="$(mktemp)"')
    copy = script.index('cp Makefile "$MK_SNAPSHOT"')
    checkout = script.index('run git checkout -B "$HEAD_BRANCH"')

    # Then the Makefile is snapshotted BEFORE the conflicted checkout …
    assert snap < checkout and copy < checkout, "the snapshot must precede the checkout"

    # … and the agent leg is reached through it, so `make` has a file that parses
    assert 'AGENT_CMD="${AGENT_CMD:-make -f $MK_SNAPSHOT rebase-bot-agent}"' in script


def test_the_agent_recipe_runs_hermes_directly_inside_the_image():
    """The container must not re-read the conflicted Makefile to launch the agent."""

    # Given the Makefile's rebase agent leg
    mk = makefiles_text()
    recipe = mk.split("rebase-bot-agent:", 1)[1].split("\nrebase-bot:", 1)[0]

    # Then it runs Hermes inline, inside the redacting public leg, as its declared lane profile
    # (issue #2929: the chain loads from the profile's config; no model flag, no alias variable)
    assert "hermes -z" in recipe
    assert "-p llgenie-pr-merge-conflict" in recipe
    assert "$(nous-alias)" not in recipe and " -m " not in recipe
    assert "$(call scrubbed_run," in recipe

    # And no nested make target exists (it would parse the conflicted file)
    assert "bash -lc 'make _rebase-bot-agent'" not in recipe
    assert "\n_rebase-bot-agent:" not in mk


# ------------------------------- one run drains the backlog (issue #462)


def _drain_step() -> dict:
    wf = yaml.safe_load((REPO / ".github" / "workflows" / "rebase-bot.yml").read_text())
    return next(s for s in wf["jobs"]["rebase"]["steps"]
                if str(s.get("name", "")).startswith("Rebase every eligible PR"))


def test_the_run_drains_every_eligible_pr_up_to_the_bound():
    """The run re-asks the sweep after each rebase instead of stopping after one PR."""

    # Given the rebase workflow's drain step
    script = _drain_step()["run"]
    wf = yaml.safe_load((REPO / ".github" / "workflows" / "rebase-bot.yml").read_text())
    on = wf.get("on") or wf.get(True)

    # When the loop, its bound and its stop condition are read
    # Then it loops up to MAX_PR, asking the sweep each time
    assert 'for i in $(seq 1 "$MAX_PR")' in script
    assert 'MAX_PR="${MAX_PR:-10}"' in script, "the step must bound itself when run alone"
    assert 'make rebase-bot-sweep REPO="$REPO" OWN_FORK=andyholst' in script
    assert 'make rebase-bot REPO="$REPO" PR="$pr" HEAD_BRANCH="$branch" HEAD_REPO="$headrepo"' in script

    # And it stops as soon as the sweep no longer says rebase
    assert 'if [ "$action" != "rebase" ]' in script and "break" in script

    # And `max_prs` is a documented dispatch input with a default
    spec = on["workflow_dispatch"]["inputs"]["max_prs"]
    assert len(spec["description"]) >= 10 and "default" in spec


def test_a_failed_rebase_is_aborted_and_reported_without_stopping_the_loop():
    """One bad PR is aborted, counted, and the rest are still processed; the run ends red."""

    # Given the drain step
    script = _drain_step()["run"]

    # When a `make rebase-bot` invocation fails
    # Then the tree is reset for the next decision, the failure counted, and the loop continues
    assert "make rebase-bot-abort" in script
    assert "failed=$((failed + 1))" in script
    assert "::warning title=Rebase failed::" in script

    # And the step exits non-zero at the end, naming the failures
    assert 'if [ "$failed" != "0" ]' in script
    assert script.rstrip().endswith("fi")


def test_the_abort_target_resets_the_tree_to_main():
    """`make rebase-bot-abort` is a documented, phony target that leaves the tree on main."""

    # Given the Makefile, README and .PHONY block
    mk = makefiles_text()
    readme = (REPO / "README.md").read_text()
    phony = mk.split(".PHONY:", 1)[1].split("\n\n", 1)[0]

    # When the abort target is read
    body = mk.split("rebase-bot-abort:", 1)[1].split("\nrebase-bot:", 1)[0]

    # Then it aborts a stopped rebase and returns to main, and it is wired like every other target
    assert "git rebase --abort" in body
    assert "git checkout -q main" in body
    assert "rebase-bot-abort" in phony
    assert "rebase-bot-abort" in readme


# ------------------- a rebase this morning must not block a rebase this afternoon (issue #467)


def test_a_pr_rebased_today_that_main_re_dirtied_is_picked_again(tmp_path):
    """The marker bounds the daily cap, not eligibility: main moving re-dirties the PR."""

    # Given a PR carried today's `rebased` marker and it is CONFLICTING again
    gh, _log = _fake_gh(tmp_path, {"search": [_marker_today(7)],
                                   "comments_by_pr": _marker_comments([7]),
                                   "prs": [_pr(7, "DIRTY", created="2026-09-01T00:00:00Z")]})

    # When the sweep runs later the same day
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst",
                   unknown_delay=0)

    # Then the PR is picked again instead of waiting for the date to roll over
    assert res["action"] == "rebase" and res["pr"] == 7, res
    assert not any("already rebased today" in r for r in res["reasons"])


def test_the_run_skips_the_prs_it_already_rebased_in_this_run(tmp_path):
    """One run must not pick the same PR twice — that is what `--skip` is for."""

    # Given two DIRTY PRs, one of which this run already rebased
    gh, _log = _fake_gh(tmp_path, {"search": [], "prs": [
        _pr(7, "DIRTY", created="2026-09-01T00:00:00Z"),
        _pr(8, "DIRTY", created="2026-09-02T00:00:00Z")]})

    # When the sweep is told to skip #7
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst",
                   unknown_delay=0, skip=[7])

    # Then it picks the other one, and says why
    assert res["action"] == "rebase" and res["pr"] == 8, res
    assert any("#7 was already rebased in this run" in r for r in res["reasons"])


def test_the_loop_passes_the_prs_it_already_did():
    """The workflow's loop tells the sweep which PRs it handled, so no PR repeats in one run."""

    # Given the drain step's script
    script = _drain_step()["run"]

    # Then it starts empty, passes SKIP to the sweep, and appends every PR it handled — the
    # successful ones AND the failed ones (a failure is still DIRTY, so re-picking it in the same
    # loop would spend another model call on the same conflict).
    assert 'skip=""' in script
    assert 'SKIP="$skip"' in script
    assert script.count('skip="${skip:+$skip,}$pr"') == 2, script


# ------------------------------ a red structural gate still publishes the rebase (issue #3388)


def test_a_failing_structural_gate_still_publishes_the_rebase(tmp_path):
    """A red structural gate records the red and still force-pushes the rebased head."""
    work, remote, env = _scratch_repo(tmp_path)
    # The stock fixture conflicts. Replace the PR branch with a clean addition so the
    # actor reaches the gate instead of stopping in the conflict hand-off.
    base = subprocess.run(["git", "-C", str(work), "rev-parse", "feat/conflict^"],
                          capture_output=True, text=True, check=True).stdout.strip()
    subprocess.run(["git", "-C", str(work), "checkout", "-q", "-B", "feat/conflict", base],
                   check=True, env=env)
    (work / "extra.txt").write_text("added\n")
    subprocess.run(["git", "-C", str(work), "add", "extra.txt"], check=True, env=env)
    subprocess.run(["git", "-C", str(work), "commit", "-qm", "add a file"], check=True, env=env)
    subprocess.run(["git", "-C", str(work), "push", "-q", "--force", "fork", "feat/conflict"],
                   check=True, env=env)
    subprocess.run(["git", "-C", str(work), "checkout", "-q", "main"], check=True, env=env)
    before = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "feat/conflict"],
                            capture_output=True, text=True, check=True).stdout.strip()

    r = _run_actor(tmp_path, work, env, "true", gates="false")

    assert r.returncode == 0, r.stdout + r.stderr
    after = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "feat/conflict"],
                           capture_output=True, text=True, check=True).stdout.strip()
    assert before != after, "a failing gate must still publish the rebased branch"
    assert "recording the red and still publishing" in r.stderr
    main = subprocess.run(["git", "--git-dir", str(remote), "rev-parse", "main"],
                          capture_output=True, text=True, check=True).stdout.strip()
    anc = subprocess.run(["git", "--git-dir", str(remote), "merge-base", "--is-ancestor", main, after])
    assert anc.returncode == 0, "the published head must contain main"


def test_the_default_gate_chain_and_the_pull_it_needs():
    """The default gates are chained with &&, and the workflow pulls the image lint runs in."""
    script = (REPO / "scripts" / "rebase_bot.sh").read_text()
    wf = (REPO / ".github" / "workflows" / "rebase-bot.yml").read_text()

    # Then every gate is required, not just the last one
    line = next(l for l in script.splitlines() if l.startswith('GATES="${GATES:-'))
    assert "make -n ci-unit && make lint && make check-wiring" in line, line

    # And the runner pulls the test image before the drain step needs it
    assert "make test-image" in wf
    assert wf.index("make test-image") < wf.index("Rebase every eligible PR")


def test_a_conflicted_pr_with_no_checks_is_a_decision_not_a_crash(tmp_path):
    """Run 40700214889's failure: `gh pr checks` exits 1 "no checks reported" on the DIRTY PR.

    A conflicted PR gets no CI run at all (GitHub builds no merge ref), so "no checks reported" is
    the NORMAL answer for exactly the PR this bot exists to rebase. Reading that exit code as a
    crash killed the sweep on its own target and left the PR with no checks forever (issue #801).
    """

    # Given a conflicted (DIRTY) PR with no checks at all, which makes `gh pr checks` exit 1
    gh, _log = _fake_gh(tmp_path, {"search": [], "prs": [_pr(789, "DIRTY", head=OWNER)],
                                   "no_checks_by_pr": ["789"]})

    # When  the sweep judges the open PRs
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")

    # Then  it answers with the rebase decision instead of dying on the checks read
    assert res["action"] == "rebase", res
    assert res["pr"] == 789


def test_a_real_read_failure_names_the_pr_it_prevented(tmp_path, capsys):
    """A crash must name the PR: a bare exit code hid the one PR that needed the rebase (#801)."""

    # Given a PR whose comments read fails for a reason that is NOT "no checks reported"
    gh, _log = _fake_gh(tmp_path, {"search": [], "prs": [_pr(812, "DIRTY", head=OWNER)],
                                   "fail_comments_by_pr": ["812"]})

    # When  the sweep judges the open PRs
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")

    # Then  the decision is an error that names the PR, and no rebase is claimed from a partial scan
    assert res["action"] == "error", res
    assert any("#812" in c for c in res["crashed"]), res
    assert "#812" in capsys.readouterr().out


def test_the_cli_reports_the_named_failure_on_stdout_and_exits_non_zero(tmp_path, capsys):
    """`make rebase-bot-sweep` must print what it could not read before the workflow goes red."""

    # Given the same unreadable PR, driven through the CLI the workflow actually calls
    gh, _log = _fake_gh(tmp_path, {"search": [], "prs": [_pr(812, "DIRTY", head=OWNER)],
                                   "fail_comments_by_pr": ["812"]})

    # When  the CLI runs
    rc = rb.main(["--gh", str(gh), "--repo", f"{OWNER}/{NAME}", "--today", "2026-10-14",
                  "--own-fork", "andyholst"])
    out = capsys.readouterr().out

    # Then  it prints the decision and the named failure, and exits non-zero
    assert rc == 1
    assert "action=error" in out, out
    assert "error=#812" in out, out


# ---- the four outcomes of one PR's merge state (issue #801) --------------------------------
# Four, never three: `UNKNOWN` is its own answer (#453) and a crashed read is its own answer (#801).
# The negative control in each case is the outcome it must NOT be — that is the assertion a future
# refactor breaks first, and it is why each case asserts a pair rather than a single value.


def test_a_conflicted_pr_is_a_rebase():
    assert rb.outcome("DIRTY") is rb.REBASE
    assert rb.outcome("BEHIND") is rb.REBASE
    assert rb.outcome("dirty") is rb.REBASE, "the state is case-insensitive"


def test_a_clean_pr_is_none_not_defer():
    assert rb.outcome("MERGEABLE") is rb.NONE
    assert rb.outcome("BLOCKED") is rb.NONE, "a required check pending is not a rebase"
    assert rb.outcome("CLEAN") is rb.NONE
    assert rb.outcome("MERGEABLE") is not rb.DEFER


def test_an_uncomputed_state_is_defer_and_never_none():
    assert rb.outcome("UNKNOWN") is rb.DEFER
    assert rb.outcome("") is rb.NONE, "an absent field is not UNKNOWN — gh omitted it"
    assert rb.outcome("UNKNOWN") is not rb.NONE, "collapsing this is what left #445-#447 stale"


def test_a_crashed_read_is_error_even_with_a_rebasable_state():
    assert rb.outcome("DIRTY", crashed=True) is rb.ERROR
    assert rb.outcome("UNKNOWN", crashed=True) is rb.ERROR
    assert rb.outcome("DIRTY", crashed=True) is not rb.REBASE, (
        "a crashed read must never be read as 'this PR needs a rebase' — the sweep did not see it")


def test_a_conflicted_mergeable_wins_over_a_pending_state():
    # `mergeable: CONFLICTING` is a real conflict even when the state reads BLOCKED (a required
    # review pending) or UNSTABLE (a check failing) — GitHub masks the conflict behind the review
    # (issue #1566, the #536 class). Reading the state alone skips the exact PR the sweep exists for.
    assert rb.outcome("BLOCKED", mergeable="CONFLICTING") is rb.REBASE
    assert rb.outcome("UNSTABLE", mergeable="CONFLICTING") is rb.REBASE
    assert rb.outcome("CLEAN", mergeable="CONFLICTING") is rb.REBASE
    assert rb.outcome("BLOCKED", mergeable="conflicting") is rb.REBASE, "mergeable is case-insensitive"
    # a plain BLOCKED PR (no conflict) is still not a rebase — the override is the conflict, not the field
    assert rb.outcome("BLOCKED", mergeable="MERGEABLE") is rb.NONE
    assert rb.outcome("BLOCKED") is rb.NONE, "existing pending-state semantics are unchanged"


def test_a_conflicted_mergeable_does_not_override_a_crash():
    assert rb.outcome("BLOCKED", crashed=True, mergeable="CONFLICTING") is rb.ERROR, (
        "a crash is the outcome of the same decision; a conflict must never convert it into a rebase")


def test_the_four_outcomes_are_distinct_values():
    """The structural control: a refactor that collapses two outcomes cannot keep these four names."""
    values = {rb.REBASE, rb.NONE, rb.DEFER, rb.ERROR}
    assert len(values) == 4, values


# ---- item 4: a crashed sweep surfaces on the PR it prevented (issue #801) -------------------


def test_a_crashed_sweep_comments_on_the_pr_it_could_not_read():
    """A DIRTY PR has no CI run and `fix-bot` only watches failing checks, so a red run alone is invisible."""
    posted = []

    def fake_post(gh, args):
        posted.append(args)
        return "https://example.invalid/comment"

    surfaced = rb.surface_crashes(
        "gh", "o/r", ["#789 (agent/issue-772-a-scaffolded) could not be read: gh pr view failed"], fake_post)

    assert surfaced == [789]
    assert len(posted) == 1
    assert posted[0][:4] == ["pr", "comment", "789", "--repo"]
    body = posted[0][posted[0].index("--body") + 1]
    assert "could not decide this PR" in body
    assert "#789 (agent/issue-772-a-scaffolded) could not be read" in body, "the cause is quoted verbatim"
    assert "#801" in body


def test_one_comment_per_pr_even_when_several_reads_of_it_crashed():
    posted = []
    surfaced = rb.surface_crashes(
        "gh", "o/r",
        ["#42 (b) could not be read: boom", "#42 (b) could not be read: boom again", "#43 (c) could not be read: x"],
        lambda gh, args: posted.append(args))
    assert surfaced == [42, 43], "no duplicate comments on the same PR"
    assert len(posted) == 2


def test_a_crash_line_without_a_pr_number_posts_nothing():
    """The control: a failure that names no PR must not invent one, and must not go silent either."""
    posted = []
    assert rb.surface_crashes("gh", "o/r", ["the PR list could not be read"], lambda gh, args: posted.append(args)) == []
    assert posted == []


# ------------------------------------------------------------------------------------- #2975
def test_this_legs_fake_refuses_the_513_author_association_request(tmp_path):
    """The guard covers the pr|issue|run roster exactly like the scanner: a
    bad field on `pr view` dies like real gh, and the leg's real
    `gh search prs --json number` stays a valid answer."""
    gh, _log = _fake_gh(tmp_path)
    boom = subprocess.run(
        [str(gh), "pr", "view", "7", "--repo", "asimov-agent/llgenie",
         "--json", "authorAssociation"],
        capture_output=True, text=True,
    )
    assert boom.returncode == 1
    assert 'Unknown JSON field: "authorAssociation"' in boom.stderr
    ok = subprocess.run(
        [str(gh), "search", "prs", "--repo", "asimov-agent/llgenie",
         "--updated", ">=2026-10-14", "--json", "number", "--limit", "50"],
        capture_output=True, text=True,
    )
    assert ok.returncode == 0


# ------------------------------------------------------------------------------------- #3271
#: The grammar the verdict consumer used BEFORE #3469, kept here as the negative control: it
#: matched a decimal run and silently dropped the kanban task id the reviewer writes (#3358).
_OLD_DECIMAL_ONLY_RE = re.compile(
    r"<!--\s*bot-claim:\s*(?P<bot>[A-Za-z0-9_.-]+)\s+"
    r"(?P<at>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\s+verdict"
    r"(?:\s+ttl=(?P<ttl>\d+)m)?(?:\s+run=(?P<run>\d+))?\s*-->")

#: The two `run=` shapes the producer can publish: a decimal workflow run, and the kanban task
#: id the reviewer is told to write (issue #3358).
RUN_SHAPES: tuple[int | str, ...] = (327001, "t_8d737592")


def _verdict_comment(bot="pr-reviever", when=None, run: int | str = 327001):
    """The claim record #3270 defines: a live reviewer verdict on this PR's own thread."""
    when = when or _stamp(2)
    body = (f"<!-- bot-claim: {bot} {when} verdict ttl=240m run={run} -->\n"
            f"`{bot}` is writing a verdict on this head. Other bots: leave it alone.")
    return {"body": body, "createdAt": when, "author": {"login": "github-actions[bot]"}}


def _verdict_done(bot="pr-reviever", when=None):
    """The reviewer's OWN release marker (#3271's rule: only their own done frees the claim)."""
    return {"body": f"<!-- bot-done: {bot} {when or _stamp(1)} done -->"}


def test_a_live_verdict_claim_defers_the_rebase_and_names_the_holder(
        tmp_path, capsys, monkeypatch):
    """#3271: settled CI is NOT enough — a verdict writer is in-flight work too.

    The exact collision: #3262 had settled checks while `pr-reviever` was writing a verdict
    against head `edf68d4c`; a rebase landed at 07:22:44Z and invalidated the premise twice.
    """
    # Given a behind PR with settled green checks and a live `pr-reviever` verdict claim
    monkeypatch.setenv("GITHUB_RUN_ID", "46237275041")
    monkeypatch.setattr(rb.bot_claims, "_LIVE", {})
    gh, log = _fake_gh(tmp_path, {
        "search": [],
        "prs": [_pr(3271, "BLOCKED", created="2026-11-29T07:00:00Z", mergeable="MERGEABLE")],
        "behind_by_branch": {"feat/3271": {"behind": True}},
        "checks_by_pr": {"3271": ["SUCCESS"]},             # settled: the verdict is the blocker
        "comments_by_pr": {"3271": [_verdict_comment()]},
        "runs_by_id": {"327001": {"status": "in_progress", "conclusion": ""}},
    })
    # When  the CLI judges that PR through the same gh the workflow drives
    rc = rb.main(["--gh", str(gh), "--repo", f"{OWNER}/{NAME}", "--today", "2026-10-14",
                  "--own-fork", "andyholst", "--unknown-delay", "0"])
    out = capsys.readouterr().out
    # Then  no rebase is chosen; a `deferred=#` line, the holder's name and one deduped
    #       shared bot-defer marker (not a bot-claim) are left on the thread
    assert rc == 0 and "action=none" in out, out
    assert "deferred=#3271" in out.splitlines(), out
    assert any("in-flight verdict by pr-reviever" in line for line in out.splitlines()), out
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    comments = [c for c in calls if c[:2] == ["pr", "comment"] and c[2] == "3271"]
    assert len(comments) == 1, calls
    body = comments[0][comments[0].index("--body") + 1]
    assert "pr-reviever" in body, body
    marks = [m for m in rb.bot_claims.DEFER_RE.finditer(body)
             if (m.group("bot") or "").lower() == rb.bot_claims.REBASER.lower()
             and m.group("work") == rb.VERDICT_DEFER_WORK]
    assert len(marks) == 1 and int(marks[0].group("run")) == 46237275041, body
    assert bot_claims_occupied_without_verdict_support(body) is None, body


def bot_claims_occupied_without_verdict_support(body: str):
    """A deferral is NOT a claim: it must not lock the PR against another bot (#3257)."""
    from scripts import bot_claims
    return bot_claims.occupied([{"body": body}], "fix-bot", is_live=lambda _rid: True)


def test_a_verdict_claim_releases_only_on_the_reviewers_done(tmp_path, monkeypatch):
    """Negative control: another bot's `bot-done` cannot free a reviewer's live verdict."""
    # Given one live reviewer verdict claim on this PR
    monkeypatch.setattr(rb.bot_claims, "_LIVE", {})
    claim = _verdict_comment()
    # When  another bot's done, the reviewer's done, TTL expiry or a dead run are read
    rebase_done = {"body": f"<!-- bot-done: rebase-bot {_stamp(1)} rebased -->"}
    assert rb.live_verdict_holder([claim, rebase_done], is_live=lambda _rid: True) == "pr-reviever"
    reviewer_done = {"body": f"<!-- bot-done: pr-reviever {_stamp(1)} done -->"}
    assert rb.live_verdict_holder([claim, reviewer_done], is_live=lambda _rid: True) is None
    expired = _verdict_comment(when=_stamp(5 * 60))     # older than its announced 240m TTL
    assert rb.live_verdict_holder([expired, rebase_done], is_live=lambda _rid: True) is None
    ended = rb.live_verdict_holder([claim], is_live=lambda _rid: False)
    # Then  only that reviewer's done, its announced TTL or its run ending releases the claim
    assert ended is None


def test_the_pr_becomes_eligible_again_after_the_verdict_is_done(tmp_path, monkeypatch):
    """The requeue half: once the reviewer posts `bot-done`, the next sweep takes the PR."""
    # Given a behind PR whose earlier verdict claim now has the reviewer's own bot-done
    monkeypatch.setattr(rb.bot_claims, "_LIVE", {})
    done = {"body": f"<!-- bot-done: pr-reviever {_stamp(1)} done -->"}
    gh, _log = _fake_gh(tmp_path, {
        "search": [],
        "prs": [_pr(3272, "BLOCKED", created="2026-11-29T07:00:00Z", mergeable="MERGEABLE")],
        "behind_by_branch": {"feat/3272": {"behind": True}},
        "checks_by_pr": {"3272": ["SUCCESS"]},
        "comments_by_pr": {"3272": [_verdict_comment(run=327002), done]},
        "runs_by_id": {"327002": {"status": "in_progress", "conclusion": ""}},
    })
    # When  the sweep judges the PR again against its live head
    res = rb.sweep(str(gh), f"{OWNER}/{NAME}", today="2026-10-14", own_fork="andyholst")
    # Then  it is eligible again, with no verdict or checks deferral left behind
    assert res["action"] == "rebase" and res["pr"] == 3272, res
    assert res["verdict_deferred"] == {} and res["deferred"] == [], res


# ------------------------------------------------------------------------------------- #3469
#: The consumer used to spell the run token `run=(\d+)` locally, so the kanban task id the
#: reviewer is told to write (issue #3358) was invisible to the lane that rebases.


def test_every_run_token_shape_is_read_by_the_verdict_consumer(tmp_path, monkeypatch):
    """#3469: the claim grammar is the producer's, and both run shapes live in it."""
    # Given the two run tokens the reviewer and the CI leg can write, with a foreign done
    # that must never release a verdict it did not own
    monkeypatch.setattr(rb.bot_claims, "_LIVE", {})
    foreign_done = {"body": f"<!-- bot-done: fix-bot {_stamp(1)} repaired -->"}
    # When  each shape is read as a verdict claim by this consumer and by the shared reader,
    #       and when the old decimal-only grammar reads the same markers
    holders, parses, old_parses = [], [], []
    for run in RUN_SHAPES:
        claim = _verdict_comment(run=run)
        holders.append(rb.live_verdict_holder([claim, foreign_done], is_live=lambda _rid: True))
        parses.append(bool(rb.bot_claims.CLAIM_RE.search(claim["body"])))
        old_parses.append(bool(_OLD_DECIMAL_ONLY_RE.search(claim["body"])))
    # Then  both shapes are live claims naming the reviewer, the old grammar matched only the
    #       decimal one, and the consumer's token is the shared constant, not a local copy
    assert holders == ["pr-reviever", "pr-reviever"], holders
    assert parses == [True, True], parses
    assert old_parses == [True, False], old_parses
    assert "(?P<run>\\d+)" not in rb.VERDICT_CLAIM_RE.pattern, rb.VERDICT_CLAIM_RE.pattern
    assert rb.bot_claims.RUN_TOKEN in rb.VERDICT_CLAIM_RE.pattern, rb.VERDICT_CLAIM_RE.pattern


def test_a_task_id_verdict_claim_releases_like_a_decimal_one(tmp_path, monkeypatch):
    """The release rule is shape-independent: own done, announced TTL, or an ended run (#3469)."""
    # Given a live verdict claim keyed by a kanban task id
    monkeypatch.setattr(rb.bot_claims, "_LIVE", {})
    claim = _verdict_comment(run="t_8d737592")
    # When  the reviewer's own done, the TTL, or the run ending are read
    assert rb.live_verdict_holder([claim], is_live=lambda _rid: True) == "pr-reviever"
    assert rb.live_verdict_holder([claim], is_live=lambda _rid: None) == "pr-reviever"
    assert rb.live_verdict_holder([claim, _verdict_done()], is_live=lambda _rid: True) is None
    assert rb.live_verdict_holder([_verdict_comment(run="t_8d737592", when=_stamp(5 * 60))],
                                  is_live=lambda _rid: True) is None
    # Then  only those three release it; another bot's done never frees a verdict it did not own
    assert rb.live_verdict_holder(
        [claim, {"body": f"<!-- bot-done: rebase-bot {_stamp(1)} rebased -->"}],
        is_live=lambda _rid: True) == "pr-reviever"


def test_a_task_id_verdict_claim_defers_the_sweep(tmp_path, capsys, monkeypatch):
    """#3469 end-to-end: the deferral, not just the parse, follows a kanban-id claim."""
    # Given a behind PR with settled green checks and a verdict claim keyed by a task id
    monkeypatch.setenv("GITHUB_RUN_ID", "46237275041")
    monkeypatch.setattr(rb.bot_claims, "_LIVE", {})
    gh, log = _fake_gh(tmp_path, {
        "search": [],
        "prs": [_pr(3469, "BLOCKED", created="2026-11-29T07:00:00Z", mergeable="MERGEABLE")],
        "behind_by_branch": {"feat/3469": {"behind": True}},
        "checks_by_pr": {"3469": ["SUCCESS"]},
        "comments_by_pr": {"3469": [_verdict_comment(run="t_8d737592"),
                                    {"body": f"<!-- bot-defer: rebase-bot {_stamp(1)} verdict "
                                            f"run=t_8d737592 -->"}]},
        "runs_by_id": {"t_8d737592": {"status": "in_progress", "conclusion": ""}},
    })
    # When  the CLI judges that PR through the same gh the workflow drives
    rc = rb.main(["--gh", str(gh), "--repo", f"{OWNER}/{NAME}", "--today", "2026-10-14",
                  "--own-fork", "andyholst", "--unknown-delay", "0"])
    out = capsys.readouterr().out
    # Then  no rebase is chosen, the tracker line names the deferral, and the thread carries the
    #       same deduped `work=verdict` bot-defer record the decimal case produces
    assert rc == 0 and "action=none" in out, out
    assert "deferred=#3469" in out.splitlines(), out
    assert any("in-flight verdict by pr-reviever" in line for line in out.splitlines()), out
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    comments = [c for c in calls if c[:2] == ["pr", "comment"] and c[2] == "3469"]
    assert len(comments) == 1, calls
    body = comments[0][comments[0].index("--body") + 1]
    marks = [m for m in rb.bot_claims.DEFER_RE.finditer(body)
             if (m.group("bot") or "").lower() == rb.bot_claims.REBASER.lower()
             and m.group("work") == rb.VERDICT_DEFER_WORK]
    # The pre-existing task-id defer marker is not this run's, so one fresh record is posted —
    # and reading it did not raise on the non-numeric token (#3469)
    assert len(marks) == 1 and marks[0].group("run") == "46237275041", body


# ------------------------------------------------------------------------------------- #3316
#: The workflow invokes the sweep with `OWN_FORK=andyholst` (rebase-bot.yml); the fixtures below
#: use that fork head so the fork case (#3285) is exercised exactly as production reads it.
STALE_SWEEP_BASE = ["--repo", f"{OWNER}/{NAME}", "--today", "2026-11-29",
                    "--own-fork", "andyholst", "--unknown-attempts", "1", "--unknown-delay", "0"]


def _stale_gh(tmp_path, *, behind_by=9, comments=None, runs=None):
    pr = _pr(3296, "BLOCKED", mergeable="MERGEABLE")
    return _fake_gh(tmp_path, {"prs": [pr],
                               "behind_by_branch": {"feat/3296": {"behind": behind_by > 0,
                                                                   "behind_by": behind_by}},
                               "comments_by_pr": comments or {},
                               "runs_by_head": runs or {},
                               "nochecks": [3296]}), pr


def test_stale_behind_readout_carries_read_time_fields_and_a_named_next_owner(tmp_path, capsys):
    """One line, measured at read time: live head, behind-by, status, main sha, next owner/event."""
    (gh, _log), pr = _stale_gh(tmp_path)
    rb.main(["--gh", str(gh), *STALE_SWEEP_BASE])
    lines = [l for l in capsys.readouterr().out.splitlines()
             if l.startswith("deferred=stale-behind ")]
    assert len(lines) == 1
    fields = dict(part.split("=", 1) for part in lines[0].split()[2:] if "=" in part)
    # The head is the LIVE headRefOid from the PR row, never a sha copied from a stale brief.
    assert fields["head"] == pr["headRefOid"]
    assert fields["behind"] == "9"
    assert fields["mergeStateStatus"] == "BLOCKED"   # GraphQL state, not the decision's BEHIND
    assert fields["main"] == "a" * 40                # compare's live base_commit.sha
    assert fields["live-runs"] == "0"
    assert fields["state"] == "OPEN"
    assert fields["head-repo"] == "andyholst"       # fork case is explicit, never a push target
    assert fields["next-owner"] == rb.STALE_NEXT_OWNER
    assert fields["next-event"] == rb.STALE_NEXT_EVENT
    assert fields["at"].endswith("Z")


def test_fresh_pr_is_not_a_stale_behind_deferral(tmp_path, capsys):
    """Negative control 1: behind_by=0 produces no readout even when the PR is BLOCKED."""
    (gh, _log), _pr_row = _stale_gh(tmp_path, behind_by=0)
    rb.main(["--gh", str(gh), *STALE_SWEEP_BASE])
    assert "deferred=stale-behind" not in capsys.readouterr().out


def test_live_bot_claim_suppresses_the_stale_behind_deferral(tmp_path, capsys):
    """Negative control 2: a PR with a live bot-claim is owned, not stale-unowned."""
    claim = _claim(bot="llgenie-issse-implementer", work="fix")
    (gh, _log), _pr_row = _stale_gh(tmp_path, comments={"3296": [claim]})
    rb.main(["--gh", str(gh), *STALE_SWEEP_BASE])
    assert "deferred=stale-behind" not in capsys.readouterr().out


def test_active_landing_task_suppresses_the_stale_behind_deferral(tmp_path, capsys):
    """Negative control 3: a MERGEABLE PR with an active landing task is owned by that task."""
    (gh, _log), _pr_row = _stale_gh(tmp_path)
    rb.main(["--gh", str(gh), *STALE_SWEEP_BASE, "--landing-prs", "3296"])
    assert "deferred=stale-behind" not in capsys.readouterr().out


def test_a_live_check_run_at_the_head_suppresses_the_stale_behind_deferral(tmp_path, capsys):
    """A head being decided by CI is not an unowned head: re-measure after it concludes."""
    pr = _pr(3296, "BLOCKED", mergeable="MERGEABLE")
    (gh, _log), _row = _stale_gh(tmp_path, runs={pr["headRefOid"]: ["in_progress", "completed"]})
    rb.main(["--gh", str(gh), *STALE_SWEEP_BASE])
    assert "deferred=stale-behind" not in capsys.readouterr().out


def test_the_readout_never_feeds_the_rebase_decision(tmp_path):
    """#1015: the sweep's rebase pick is unchanged by the readout; ownership still gates."""
    owned = tmp_path / "owned"
    owned.mkdir()
    (without_gh, _), _pr_row = _stale_gh(tmp_path)
    (with_claim_gh, _), _ = _stale_gh(owned, comments={"3296": [
        _claim(bot="llgenie-issse-implementer", work="fix")]})
    a = rb.sweep(str(without_gh), f"{OWNER}/{NAME}", today="2026-11-29", own_fork="andyholst")
    b = rb.sweep(str(with_claim_gh), f"{OWNER}/{NAME}", today="2026-11-29", own_fork="andyholst")
    # The stale line is a MEASUREMENT: it is emitted even for the PR this run picks, and the
    # decision is still made by the old ownership/outcome path — never by the readout.
    assert (a["action"], a["pr"]) == ("rebase", 3296)
    assert len(a["deferred_stale"]) == 1
    assert "deferred_stale" in b


def test_fork_head_is_reported_by_immutable_sha_when_its_branch_is_not_in_the_base(tmp_path, capsys):
    """#3285: a fork branch 404s in the base repo; its head SHA still measures and reports."""
    gh, _log = _fake_gh(tmp_path, {"prs": [_pr(3285, "BLOCKED", mergeable="MERGEABLE",
                                             head="andyholst")],
                                   "behind_by_branch": {"feat/3285": {"behind": True,
                                                                       "behind_by": 15}},
                                   "fail_compare_for": ["feat/3285"],
                                   "comments_by_pr": {}, "runs_by_head": {}, "nochecks": [3285]})
    rb.main(["--gh", str(gh), *STALE_SWEEP_BASE])
    lines = [l for l in capsys.readouterr().out.splitlines()
             if l.startswith("deferred=stale-behind ")]
    assert len(lines) == 1
    fields = dict(part.split("=", 1) for part in lines[0].split()[2:] if "=" in part)
    assert fields["head"] == f"{3285:040d}" and fields["head-repo"] == "andyholst"
    assert fields["behind"] == "15"


def test_readout_covers_prs_after_the_one_the_decision_picks(tmp_path, capsys):
    """The decision returns at its pick; the readout must still see every later stale PR."""
    older = _pr(3296, "BLOCKED", mergeable="MERGEABLE", created="2026-10-01T00:00:00Z")
    newer = _pr(3281, "BLOCKED", mergeable="MERGEABLE", created="2026-10-02T00:00:00Z")
    gh, _log = _fake_gh(tmp_path, {"prs": [newer, older],
                                   "behind_by_branch": {"feat/3296": {"behind": True,
                                                                       "behind_by": 9},
                                                        "feat/3281": {"behind": True,
                                                                      "behind_by": 11}},
                                   "comments_by_pr": {}, "runs_by_head": {},
                                   "nochecks": [3296, 3281]})
    rb.main(["--gh", str(gh), *STALE_SWEEP_BASE])
    out = capsys.readouterr().out
    # Sorting by createdAt makes #3296 the pick; #3281 is NEVER reached by the decision loop,
    # yet both must appear in the persisted readout — one line per qualifying PR.
    assert "action=rebase" in out and "pr=3296" in out
    assert len([l for l in out.splitlines() if l.startswith("deferred=stale-behind ")]) == 2
    assert "#3281" in out and "#3296" in out
