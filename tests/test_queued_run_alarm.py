"""The queued-run alarm: a stuck runner must be loud, not an eternal `pending` (issue #254).

`gh` is stubbed on PATH (the repo's allowance for an external CLI), so the decision logic runs
for real: which jobs count as stuck, what the report says, when the sweep goes red, and WHERE the
report lands.

A workflow run id is not an issue number — the first version posted to `/issues/{run_id}/comments`
and every POST 404'd while the job stayed green (#294). So the delivery is asserted by TARGET: the
PR the run's head branch belongs to, else one deduped issue per stuck runner label, and a delivery
that fails makes the run fail (exit 3) instead of passing quietly.

Two CLI facts measured live (gh 2.102.0) are pinned below, because a fake `gh` that answers
whatever the code asks is exactly how the run-id bug shipped:

  * `gh run view --json` has NO `pullRequests` field ("Unknown JSON field: pullRequests");
  * the REST run object's `pull_requests` array is EMPTY for a fork-PR run (#277, #170), so the PR
    is resolved from the run's head branch with `gh pr list --head <branch>`.
"""
from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ALARM = REPO / "scripts" / "queued_run_alarm.py"
from scripts import queued_run_alarm as alarm
from scripts import issue_body

import gh_fake  # the shared fake-gh field guard (issue #2975)

OWNER = "asimov-agent"


def gh_stub(tmp_path: Path, runs, jobs: dict, existing_comments: dict | None = None,
            fail=False, job_details: dict | None = None, run_meta: dict | None = None,
            pr_list: dict | None = None, open_issues: list | None = None,
            fail_post=False, fail_run_meta=False, branches: dict | None = None) -> Path:
    """A `gh` answering run list / run view / the REST run object / pr list / comments / issue
    list, logging every mutating call so the TARGET can be asserted. `branches` maps a head branch
    to whether it exists (default: yes); a missing branch answers HTTP 404."""
    bin_dir = tmp_path / "bin"; bin_dir.mkdir(exist_ok=True)
    scenario = tmp_path / "scenario.json"
    scenario.write_text(json.dumps({"runs": runs, "jobs": jobs,
                                    "comments": existing_comments or {},
                                    "details": job_details or {},
                                    "run_meta": run_meta or {},
                                    "pr_list": pr_list or {},
                                    "issues": open_issues or [],
                                    "branches": branches or {}}))
    log = tmp_path / "gh-calls"; log.write_text("")
    gh = bin_dir / "gh"
    gh.write_text(f"""#!/usr/bin/env python3
import json, pathlib, sys
{gh_fake.preamble(Path(__file__).resolve().parent)}
sc = json.loads(pathlib.Path("{scenario}").read_text())
a = sys.argv[1:]
with open("{log}", "a") as fh:
    print(" ".join(a), file=fh)
if {"fail" if fail else "False"}:
    sys.exit(1)
POSTING = (a[:1] == ["api"] and "-X" in a) or a[:2] == ["issue", "create"]
if POSTING:
    if {"fail_post" if fail_post else "False"}:
        print("HTTP 404: Not Found", file=sys.stderr)
        sys.exit(1)
    sys.exit(0)
if "/actions/runs/" in " ".join(a):
    rid = a[1].split("/")[-1]
    if {"fail_run_meta" if fail_run_meta else "False"}:
        print("HTTP 500: boom", file=sys.stderr)
        sys.exit(1)
    print(json.dumps(sc["run_meta"].get(rid, {{}})))
elif a[:2] == ["run", "list"]:
    # answer per requested status: the fixtures describe all runs
    print(json.dumps(sc["runs"]))
elif a[:2] == ["run", "view"]:
    print(json.dumps({{"jobs": sc["jobs"].get(a[2], [])}}))
elif a[:2] == ["pr", "list"]:
    print(json.dumps(sc["pr_list"].get(a[a.index("--head") + 1], [])))
elif a[:2] == ["issue", "list"]:
    print(json.dumps(sc["issues"]))
elif a[:1] == ["api"] and "/actions/jobs/" in a[1]:
    print(json.dumps(sc["details"].get(a[1].split("/")[-1], {{}})))
elif a[:1] == ["api"] and "/git/ref/heads/" in a[1]:
    branch = a[1].split("/git/ref/heads/")[-1]
    if sc["branches"].get(branch, True):
        print(json.dumps({{"ref": branch}}))
    else:
        print("HTTP 404: Not Found", file=sys.stderr)
        sys.exit(1)
elif a[:1] == ["api"]:
    rid = a[1].rstrip("/comments").split("/")[-1]
    print(json.dumps(sc["comments"].get(rid, [])))
else:
    sys.exit(f"unexpected gh call: {{a}}")
""")
    gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
    return log


def run_alarm(tmp_path: Path, args: list[str]):
    env = dict(os.environ)
    env["PATH"] = f"{tmp_path / 'bin'}:{env['PATH']}"
    return subprocess.run([sys.executable, str(ALARM), *args], cwd=str(tmp_path),
                          env=env, capture_output=True, text=True, timeout=60)


def job(name, status="queued", started="2026-10-14T04:22:35Z", labels=("macos-15-intel",)):
    return {"name": name, "status": status, "startedAt": started, "labels": list(labels)}


RUN = [{"databaseId": 111, "workflowName": "CI", "headBranch": "fix/thing", "url": "u"}]
#: A pull_request run (the normal case): run 111 reports on PR 42, head branch `fix/thing`.
RUN_META = {"111": {"event": "pull_request", "head_branch": "fix/thing"}}
PR_LIST = {"fix/thing": [{"number": 42, "state": "OPEN"}]}
#: A schedule/push run: no pull request anywhere.
RUN_META_PUSH = {"111": {"event": "schedule", "head_branch": "main"}}
REPO_SLUG = f"{OWNER}/llgenie"


def test_a_long_queued_job_is_reported_and_goes_red(tmp_path):
    gh_stub(tmp_path, RUN, {"111": [job("macos / unit")]})
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "30"])
    assert r.returncode == 1, "a stuck job must make the sweep red, not silent"
    assert "macos / unit" in r.stdout and "macos-15-intel" in r.stdout
    assert "3" in r.stdout or "queued longer than 30 minutes" in r.stdout
    assert "no machine matches those labels" in r.stdout
    assert "#254" in r.stdout, "the report points at the issue that tracks the cause"


def test_a_recently_queued_job_is_not_reported(tmp_path):
    """A job that has only just been queued is normal; only a stuck one is news."""
    gh_stub(tmp_path, RUN, {"111": [job("macos / unit", started="2999-01-01T00:00:00Z")]})
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "30"])
    assert r.returncode == 0
    assert "no job has been queued longer" in r.stdout


def test_running_and_finished_jobs_are_ignored(tmp_path):
    gh_stub(tmp_path, RUN, {"111": [job("linux / unit", status="in_progress"),
                                    job("macos / lint", status="completed")]})
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG])
    assert r.returncode == 0 and "no job has been queued" in r.stdout


def test_the_threshold_is_a_parameter(tmp_path):
    gh_stub(tmp_path, RUN, {"111": [job("macos / unit", started="2026-10-14T04:22:35Z")]})
    assert run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "100000"]).returncode == 0
    assert run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "0.1"]).returncode == 1


def test_the_report_goes_on_the_run_s_pull_request(tmp_path):
    """#294: the report is posted where a human reads it — the PR — and NEVER to `/issues/<run id>`."""
    log = gh_stub(tmp_path, RUN, {"111": [job("macos / unit")]},
                  run_meta=RUN_META, pr_list=PR_LIST)
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--comment"])
    assert r.returncode == 1
    calls = log.read_text().splitlines()
    posts = [c for c in calls if c.startswith("api -X POST")]
    assert len(posts) == 1, f"exactly one comment, got {posts}"
    assert "/issues/42/comments" in posts[0], posts[0]
    assert "/issues/111/comments" not in " ".join(calls), (
        "a workflow RUN id is not an issue number: that POST 404s and the alarm writes nowhere"
    )
    assert "delivered" in r.stdout


def test_the_pr_is_found_from_the_head_branch(tmp_path):
    """Measured live: a FORK-PR run's REST `pull_requests` is empty (#277, #170) and
    `gh run view --json` rejects a `pullRequests` field outright — so the head branch is the link."""
    log = gh_stub(tmp_path, RUN, {"111": [job("macos / unit")]},
                  run_meta=RUN_META, pr_list=PR_LIST)
    run_alarm(tmp_path, ["--repo", REPO_SLUG, "--comment"])
    calls = log.read_text().splitlines()
    assert "api /repos/asimov-agent/llgenie/actions/runs/111" in calls, calls
    assert any(c.startswith("pr list") and "--head fix/thing" in c for c in calls), calls
    assert not [c for c in calls if c.startswith("run view") and "pullRequests" in c], calls


def test_a_second_sweep_does_not_comment_again(tmp_path):
    """The tool's own per-run marker keeps a twice-an-hour sweep from spamming the PR."""
    marker = "old\n\n_" + alarm.run_marker(111) + "_"
    log = gh_stub(tmp_path, RUN, {"111": [job("macos / unit")]}, run_meta=RUN_META, pr_list=PR_LIST,
                  existing_comments={"42": [{"body": marker}]})
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--comment"])
    assert r.returncode == 1
    assert not [c for c in log.read_text().splitlines() if c.startswith("api -X POST")]


def test_a_run_with_no_pr_files_one_deduped_issue_per_label(tmp_path):
    """A schedule/push run has no PR: the missing runner is a property of the LABEL, so the
    fallback is ONE issue per label, and a second sweep files nothing."""
    log = gh_stub(tmp_path, RUN, {"111": [job("macos / unit")]}, run_meta=RUN_META_PUSH)
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--comment"])
    assert r.returncode == 1
    creates = [c for c in log.read_text().splitlines() if c.startswith("issue create")]
    assert len(creates) == 1, creates
    assert "macos-15-intel" in creates[0], creates[0]
    assert not [c for c in log.read_text().splitlines() if c.startswith("api -X POST")]

    # And the filed body is the repository's issue shape, the pasted report as `## Technical`
    filed = log.read_text().split(" --body ", 1)[1]
    assert issue_body.headings(filed) == list(issue_body.SECTIONS), filed

    # Given that issue is already open (the marker in its body), a second sweep files nothing
    log2 = gh_stub(tmp_path, RUN, {"111": [job("macos / unit")]}, run_meta=RUN_META_PUSH,
                   open_issues=[{"number": 7,
                                 "body": "x\n" + alarm.label_marker("macos-15-intel")}])
    r2 = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--comment"])
    assert r2.returncode == 1
    assert not [c for c in log2.read_text().splitlines() if c.startswith("issue create")]


def test_a_failed_delivery_is_a_loud_exit_3(tmp_path):
    """The bug in #294 was a silent one: a report that never lands must fail the run."""
    gh_stub(tmp_path, RUN, {"111": [job("macos / unit")]}, run_meta=RUN_META, pr_list=PR_LIST,
            fail_post=True)
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--comment"])
    assert r.returncode == 3, r.stdout + r.stderr
    assert "DELIVERY FAILED" in r.stderr


def test_a_failed_pr_lookup_is_loud_and_still_reports(tmp_path):
    """A run whose PR cannot be resolved is an error (exit 3) — and the report still lands on the
    fallback issue, so the stuck job is not lost."""
    log = gh_stub(tmp_path, RUN, {"111": [job("macos / unit")]}, run_meta=RUN_META,
                  pr_list=PR_LIST, fail_run_meta=True)
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--comment"])
    assert r.returncode == 3, r.stdout + r.stderr
    assert "could not read the pull requests of run 111" in r.stderr
    assert "issue create" in log.read_text(), "the report still lands somewhere a human reads"


def test_dry_reports_what_it_would_post_and_posts_nothing(tmp_path):
    log = gh_stub(tmp_path, RUN, {"111": [job("macos / unit")]}, run_meta=RUN_META, pr_list=PR_LIST)
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--dry"])
    assert r.returncode == 1, "a stuck job is still red in a dry run"
    assert "would be delivered" in r.stdout
    mutating = [c for c in log.read_text().splitlines()
                if c.startswith("api -X POST") or c.startswith("issue create")]
    assert not mutating, mutating


def test_a_github_failure_is_a_loud_exit_2(tmp_path):
    gh_stub(tmp_path, RUN, {}, fail=True)
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG])
    assert r.returncode == 2 and "failed" in r.stderr


def test_the_report_names_every_label_it_saw(tmp_path):
    gh_stub(tmp_path, RUN, {"111": [job("macos / unit"), job("macos / lint", labels=("macos-14",))]})
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG])
    assert "macos-14" in r.stdout and "macos-15-intel" in r.stdout
    assert "2 job(s) queued" in r.stdout


def test_it_asks_for_queued_runs_too_not_only_in_progress(tmp_path):
    """A run whose jobs are all queued has status `queued` — an in_progress-only query misses
    exactly the stuck state this alarm exists for (found by running it live). GitHub ALSO spells a
    dispatch that has not started `pending`, so all three non-terminal statuses must be queried
    (issue #5037)."""
    log = gh_stub(tmp_path, RUN, {"111": [job("macos / unit")]})
    run_alarm(tmp_path, ["--repo", REPO_SLUG])
    lists = [l for l in log.read_text().splitlines() if l.startswith("run list")]
    statuses = [l.split("--status ")[1].split()[0] for l in lists]
    assert "queued" in statuses, f"the queued run status must be queried: {statuses}"
    assert "in_progress" in statuses, statuses
    assert "pending" in statuses, f"the pending status must be queried too: {statuses}"


def test_a_run_found_twice_is_reported_once(tmp_path):
    """Both status queries return the same run here; it must not be reported twice."""
    gh_stub(tmp_path, RUN, {"111": [job("macos / unit")]})
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG])
    assert r.returncode == 1
    assert r.stdout.count("macos / unit") == 1, r.stdout
    assert "1 job(s) queued" in r.stdout, "the run is counted once, not once per query"


def test_the_label_is_filled_from_the_job_api_when_the_list_omits_it(tmp_path):
    """`gh run view --json jobs` can leave labels empty; the job API has the label, and the
    label is what tells a maintainer WHICH runner is missing (issue #254)."""
    gh_stub(tmp_path, RUN, {"111": [job("macos / unit", labels=())]},
            job_details={"501": {"labels": ["macos-15-intel"], "runner_name": ""}})
    # the fixture job needs an id for the detail lookup
    (tmp_path / "scenario.json").write_text((tmp_path / "scenario.json").read_text().replace(
        '"labels": []', '"labels": [], "databaseId": 501'))
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG])
    assert r.returncode == 1
    assert "macos-15-intel" in r.stdout, r.stdout


def test_a_failed_detail_lookup_still_reports_the_job(tmp_path):
    """The alarm must never lose a stuck job because a detail call failed."""
    gh_stub(tmp_path, RUN, {"111": [job("macos / unit", labels=())]}, job_details={})
    (tmp_path / "scenario.json").write_text((tmp_path / "scenario.json").read_text().replace(
        '"labels": []', '"labels": [], "databaseId": 501'))
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG])
    assert r.returncode == 1 and "macos / unit" in r.stdout


def test_the_markers_name_the_run_and_the_label():
    """Two subjects, two markers: a run's news is per run, a missing runner is per label."""
    assert alarm.run_marker(111) == "<!-- queued-run-alarm: run 111 -->"
    assert alarm.label_marker("macos-15-intel") == "<!-- queued-run-alarm: label macos-15-intel -->"


def test_the_age_is_computed_from_the_job_start():
    import datetime as dt
    now = dt.datetime(2026, 10, 14, 6, 0, 0, tzinfo=dt.timezone.utc)
    assert alarm._age_minutes("2026-10-14T04:22:35Z", now) == 97.4
    assert alarm._age_minutes(None, now) is None
    assert alarm._age_minutes("not a date", now) is None


# ---- ghost-queue squat classification (issue #2656) -----------------------

def ghost_run(rid, status, branch, created="2026-11-11T20:33:00Z", workflow="CI"):
    """A full non-terminal run row for the run-level squat classifier."""
    return {"databaseId": rid, "workflowName": workflow, "headBranch": branch,
            "headSha": "f" * 40, "createdAt": created, "url": "u", "status": status}


def test_a_pending_dispatch_with_a_queued_job_alarms(tmp_path):
    """GitHub reports a dispatch that has not started as `pending` (#5037). Its queued job is still
    a stuck job and must raise the alarm, run id included."""
    runs = [{"databaseId": 512, "workflowName": "engine-build", "headBranch": "feat/pending",
             "url": "u", "status": "pending"}]
    gh_stub(tmp_path, runs, {"512": [job("cuda / build", labels=("cuda",))]},
            pr_list={"feat/pending": []})
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "30"])
    assert r.returncode == 1, r.stdout + r.stderr
    assert "cuda / build" in r.stdout and "run=512" in r.stdout, r.stdout


def test_a_pending_run_behind_a_live_sibling_is_backlog_not_a_squat(tmp_path):
    """#1704: the engine-build matrix (#917) queues one run behind an `in_progress` sibling. That
    tail row is backlog - it is counted as queue-behind, never as an orphan squat, even though the
    sibling's own classification still reddens the lane."""
    branch = "feat/serial"
    gh_stub(tmp_path, [ghost_run(513, "pending", branch), ghost_run(514, "in_progress", branch)],
            {"513": [], "514": [{"name": "linux / unit", "status": "in_progress"}]},
            pr_list={branch: []}, branches={branch: False})
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "30"])
    assert r.returncode == 1, r.stdout + r.stderr
    assert "1 queue-behind (#1704), 1 orphan squat" in r.stdout, r.stdout
    assert "run 514" in r.stdout and "run 513" not in r.stdout, r.stdout


def test_a_pending_run_with_no_sibling_is_still_an_orphan_squat(tmp_path):
    """The sibling rule protects backlog only: a `pending` row nobody is running behind, on a
    deleted branch with no open PR, is the squat this alarm was built for."""
    branch = "feat/gone"
    gh_stub(tmp_path, [ghost_run(515, "pending", branch)], {"515": []},
            pr_list={branch: []}, branches={branch: False})
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "30"])
    assert r.returncode == 1, r.stdout + r.stderr
    assert "orphan-queued" in r.stdout and "run 515" in r.stdout, r.stdout


def test_the_verdict_reports_the_scan_it_performed(tmp_path):
    """A green run must be auditable: the counts line says how many rows were read and how each
    class came out (issue #5037 acceptance)."""
    branch = "feat/deleted"
    gh_stub(tmp_path, [ghost_run(516, "queued", branch), ghost_run(517, "pending", "main")],
            {"516": [], "517": []},
            pr_list={branch: [], "main": [{"number": 5038, "state": "OPEN"}]},
            branches={branch: False, "main": True})
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "30"])
    assert "scanned 2 run(s) across the statuses GitHub emits (queued/pending/in_progress)" in r.stdout, r.stdout
    assert "0 queue-behind (#1704), 1 orphan squat, 0 expired, 0 ghost, 0 retired" in r.stdout, r.stdout


def test_an_orphan_queued_run_is_classified_orphan(tmp_path):
    """A queued run with no open PR and a deleted head branch (404) is an orphan squat."""
    branch = "feat/deleted"
    log = gh_stub(tmp_path, [ghost_run(501, "queued", branch)], {"501": []},
                  pr_list={branch: []}, branches={branch: False})
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "30"])
    assert r.returncode == 1, r.stdout + r.stderr
    assert "GHOST-RUN SQUAT" in r.stdout and "orphan-queued" in r.stdout and "run 501" in r.stdout
    assert any("/git/ref/heads/" in c for c in log.read_text().splitlines()), (
        "the orphan evidence is the head branch 404"
    )


def test_a_live_queued_run_is_not_an_orphan(tmp_path):
    """A queued run whose head branch still exists (no open PR) is live, not an orphan."""
    branch = "feat/live"
    gh_stub(tmp_path, [ghost_run(502, "queued", branch)], {"502": []},
            pr_list={branch: []}, branches={branch: True})
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "30"])
    assert r.returncode == 0, r.stdout + r.stderr
    assert "no ghost-run squat" in r.stdout


def test_an_open_pr_makes_a_deleted_branch_run_live(tmp_path):
    """A run is NOT an orphan when an OPEN pull request still tracks its head branch."""
    branch = "feat/active"
    gh_stub(tmp_path, [ghost_run(503, "queued", branch)], {"503": []},
            pr_list={branch: [{"number": 9, "state": "OPEN"}]}, branches={branch: False})
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "30"])
    assert r.returncode == 0, r.stdout + r.stderr
    assert "no ghost-run squat" in r.stdout


def test_an_in_progress_run_with_only_concluded_jobs_is_job_expiry(tmp_path):
    """A run still in_progress whose jobs have all concluded is job expiry (#1889), not a live matrix."""
    gh_stub(tmp_path, [ghost_run(504, "in_progress", "main")],
            {"504": [{"name": "ci-verdict", "status": "completed", "conclusion": "failure"}]},
            pr_list={"main": []}, branches={"main": True})
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "30"])
    assert r.returncode == 1, r.stdout + r.stderr
    assert "job expiry" in r.stdout and "run 504" in r.stdout and "#1889" in r.stdout
    assert "whose job records have all concluded" in r.stdout, r.stdout


def test_a_live_in_progress_run_is_not_expired(tmp_path):
    """A healthy in_progress run has live jobs — it is not job expiry."""
    gh_stub(tmp_path, [ghost_run(505, "in_progress", "main")],
            {"505": [{"name": "linux / unit", "status": "in_progress"}]},
            pr_list={"main": []}, branches={"main": True})
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "30"])
    assert r.returncode == 0, r.stdout + r.stderr
    assert "no ghost-run squat" in r.stdout


def test_the_squat_is_reported_once_per_episode_and_never_cancelled(tmp_path):
    """The squat files ONE deduped episode issue and never cancels a run."""
    branch = "feat/deleted"
    log = gh_stub(tmp_path, [ghost_run(506, "queued", branch)], {"506": []},
                  pr_list={branch: []}, branches={branch: False})
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "30", "--comment"])
    assert r.returncode == 1, r.stdout + r.stderr
    raw = log.read_text()
    creates = [c for c in raw.splitlines() if c.startswith("issue create")]
    assert len(creates) == 1, f"exactly one episode issue, got {creates}"
    assert not [c for c in raw.splitlines() if c.startswith("run cancel")], (
        "the alarm never cancels: cancellation is the owner's explicit word"
    )
    filed = raw.split(" --body ", 1)[1]
    assert issue_body.headings(filed) == list(issue_body.SECTIONS), filed
    assert alarm.episode_marker((506,)) in filed, filed

    # Same episode again (marker already in an open issue) -> no second filing
    marker = alarm.episode_marker((506,))
    log2 = gh_stub(tmp_path, [ghost_run(506, "queued", branch)], {"506": []},
                   pr_list={branch: []}, branches={branch: False},
                   open_issues=[{"number": 21, "body": "x\n" + marker}])
    r2 = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "30", "--comment"])
    assert r2.returncode == 1, r2.stdout + r2.stderr
    assert not [c for c in log2.read_text().splitlines() if c.startswith("issue create")]


def test_the_episode_marker_is_sorted_by_run_id():
    """The episode marker names the sorted run-id set, so a bigger squat is a fresh episode."""
    marker = alarm.episode_marker((507, 501))
    assert "501,507" in marker, marker
    assert "queued-run-squat" in marker, marker


# ---- named, never counted: the ledger and confirmed-concluded ghosts (#2888) ----

#: The squat scan consults the zero-job retirement ledger (#2600); the tests plant its OWN marker so
#: the reader's regex is exercised end to end, never a hand-copied string.
from scripts import check_zero_job_pending as _zj  # noqa: E402  via tests/conftest.py, the one import root (#796)


def _retirement_marker(run_id: int) -> str:
    return _zj._zombie_marker(run_id)


def test_ledger_retired_runs_are_named_and_never_counted(tmp_path):
    """A squat candidate the zero-job ledger already retired (#2600) is named, not counted: the
    lane stays clean and the squat scan pays no jobs/branch/PR round-trip on it (#2888)."""
    branch = "feat/deleted"
    log = gh_stub(tmp_path, [ghost_run(501, "queued", branch)], {"501": []},
                  pr_list={branch: []}, branches={branch: False},
                  open_issues=[{"number": 2601, "body": "x\n" + _retirement_marker(501)}])
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "30"])
    assert r.returncode == 0, r.stdout + r.stderr
    assert "RETIRED in the zero-job ledger" in r.stdout, r.stdout
    assert "run 501" in r.stdout and "never counted" in r.stdout, r.stdout
    raw = log.read_text().splitlines()
    assert raw.count("run view 501") <= 1, (
        "the squat scan pays no jobs round-trip on a ledger row (only the job-level stuck scan may)"
    )
    assert not [c for c in raw if "/git/ref/heads/" in c], (
        "a ledger-retired row costs no branch round-trip either"
    )


def test_a_ghost_with_all_jobs_concluded_is_named_never_counted(tmp_path):
    """The measured 43096752585 shape: past GitHub's 24h queued window, its ONE job completed, the
    row still non-terminal, no OPEN PR, head branch gone — GitHub's own cancel refuses it. The alarm
    names it as a confirmed-concluded ghost and stays clean (#2888)."""
    branch = "feat/2472-semgrep-ghost-runs"
    gh_stub(tmp_path, [ghost_run(511, "in_progress", branch)],
            {"511": [{"name": "unit", "status": "completed", "conclusion": "success"}]},
            pr_list={branch: [{"number": 2500, "state": "MERGED"}]}, branches={branch: False})
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "30"])
    assert r.returncode == 0, r.stdout + r.stderr
    assert "CONFIRMED-CONCLUDED GHOST" in r.stdout, r.stdout
    assert "run 511" in r.stdout and "Cannot cancel a workflow run that is completed" in r.stdout, r.stdout
    assert "clean: 1 confirmed-concluded ghost(s)" in r.stdout, r.stdout


def test_a_live_orphan_queued_run_still_reddens_the_lane(tmp_path):
    """The live-squat semantics are unchanged (#2656): an orphan-queued run whose jobs NEVER
    instantiated is news, not evidence — still RED, still filed as one episode."""
    branch = "feat/deleted"
    log = gh_stub(tmp_path, [ghost_run(512, "queued", branch)], {"512": []},
                  pr_list={branch: []}, branches={branch: False})
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "30", "--comment"])
    assert r.returncode == 1, r.stdout + r.stderr
    assert "GHOST-RUN SQUAT" in r.stdout and "orphan-queued" in r.stdout and "run 512" in r.stdout
    creates = [c for c in log.read_text().splitlines() if c.startswith("issue create")]
    assert len(creates) == 1, creates
    assert alarm.episode_marker((512,)) in log.read_text(), log.read_text()


def test_a_mix_names_ghosts_and_counts_only_live_squat(tmp_path):
    """One ledger-retired id, one concluded ghost, one live orphan: all three are named, only the
    live orphan counts, and the filed episode is keyed on the live id alone (#2888)."""
    branch = "feat/deleted"
    gone = "feat/2472-semgrep-ghost-runs"
    log = gh_stub(
        tmp_path,
        [ghost_run(501, "queued", branch),
         ghost_run(511, "in_progress", gone),
         ghost_run(512, "queued", branch)],
        {"501": [], "511": [{"name": "unit", "status": "completed", "conclusion": "success"}],
         "512": []},
        pr_list={branch: [], gone: [{"number": 2500, "state": "MERGED"}]},
        branches={branch: False, gone: False},
        open_issues=[{"number": 2601, "body": "x\n" + _retirement_marker(501)}])
    r = run_alarm(tmp_path, ["--repo", REPO_SLUG, "--minutes", "30", "--comment"])
    assert r.returncode == 1, r.stdout + r.stderr
    assert "run 501" in r.stdout and "RETIRED in the zero-job ledger" in r.stdout, r.stdout
    assert "run 511" in r.stdout and "CONFIRMED-CONCLUDED GHOST" in r.stdout, r.stdout
    assert "run 512" in r.stdout and "orphan-queued" in r.stdout, r.stdout
    assert "1 orphan-queued run(s)" in r.stdout, "only the LIVE orphan counts toward the episode"
    raw = log.read_text()
    creates = [c for c in raw.splitlines() if c.startswith("issue create")]
    assert len(creates) == 1, creates
    assert alarm.episode_marker((512,)) in raw, raw
    episode_ids = {int(x) for m in re.finditer(r"queued-run-squat episode ([\d,]+)", raw)
                   for x in m.group(1).split(",")}
    assert episode_ids == {512}, (
        "the ghost/retired ids must not join the filed episode marker: " + raw
    )


# ---------------------------------------------------------------------------
# fake-gh field refusal (issue #2975): this leg's fake refuses the #513 shape
# ---------------------------------------------------------------------------
def test_this_legs_fake_refuses_the_513_author_association_request(tmp_path):
    gh_stub(tmp_path, [], {})
    boom = subprocess.run(
        [str(tmp_path / "bin" / "gh"), "run", "view", "1", "--repo", "asimov-agent/llgenie",
         "--json", "authorAssociation"],
        capture_output=True, text=True,
    )
    assert boom.returncode == 1
    assert 'Unknown JSON field: "authorAssociation"' in boom.stderr
