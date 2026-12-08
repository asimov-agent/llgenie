"""The zero-job-pending detector: a dispatched run that never instantiates a job must be loud (issue #1410).

`queued_run_alarm` scans JOB ROWS; a run with `jobs.total_count == 0` is invisible to it and renders
"no job has been queued longer than 30 minutes" while the run stays `pending` forever. This detector
is the run-level complement. `gh` is stubbed on PATH so the decision logic runs for real against a
scripted answer surface.

Measured case pinned below: run 41321206783 (engine-build dispatch, head f41685f3) was
`pending`/`queued` with `jobs.total_count == 0` from 15:26:09Z until cancelled 15:47:45Z, and no
gate named it (#1410).
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone

from pathlib import Path

import scripts.check_zero_job_pending as czp  # via tests/conftest.py, the one import root (issue #796)


def _iso(minutes_ago: float) -> str:
    now = datetime.now(timezone.utc)
    t = now.timestamp() - minutes_ago * 60.0
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _gh_stub(tmp_path: Path, runs: list[dict], jobs_total: dict[int, int], monkeypatch,
             calls: Path | None = None) -> Path:
    """A `gh` answering run list (queued+pending+in_progress) and run view (jobs).

    `calls`, when given, records every `run view` run id in order — the cache tests use it to prove
    a run's jobs are read once, not twice (issue #5889).
    """
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    scenario = tmp_path / "sc.json"
    # the jobs reply uses REAL gh shape: {"jobs":[...]} with NO total_count key (measured 2026-11-06)
    jobs_reply = {str(rid): {"jobs": [{"name": f"j{n}", "status": "in_progress"} for n in range(total)]}
                  for rid, total in jobs_total.items()}
    scenario.write_text(json.dumps({"runs": runs, "jobs_reply": jobs_reply,
                                    "calls": str(calls) if calls else ""}))
    gh = bindir / "gh"
    gh.write_text("""#!/usr/bin/env python3
import json, pathlib, sys
sc = json.loads(pathlib.Path(SCENARIO).read_text())
a = sys.argv[1:]
if a[:2] == ["run", "list"]:
    status = a[a.index("--status") + 1]
    runs = [r for r in sc["runs"] if r.get("status") == status]
    print(json.dumps(runs)); sys.exit(0)
if a[:2] == ["run", "view"]:
    if sc.get("calls"):
        with open(sc["calls"], "a") as fh:
            fh.write(a[2] + "\\n")
    print(json.dumps(sc["jobs_reply"].get(a[2], {"jobs": []}))); sys.exit(0)
print("unhandled: " + " ".join(a), file=sys.stderr); sys.exit(1)
""".replace("SCENARIO", repr(str(scenario))))
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}:{__import__('os').environ['PATH']}")
    return gh


def _run(rid: int, status: str, minutes_ago: float = 60.0) -> dict:
    return {"databaseId": rid, "workflowName": "engine-build — builds and verifies EVERY engine",
            "headBranch": "main", "headSha": "f41685f3bd53f4811f8e7d1e6cc01d096a787e54",
            "createdAt": _iso(minutes_ago), "url": f"http://x/{rid}", "status": status}


def test_a_zero_job_run_pending_long_enough_is_flagged(tmp_path, monkeypatch, capsys):
    """The measured #1410 case: one engine-build dispatch pending 60 min with total_count==0."""
    _gh_stub(tmp_path, [_run(41321206783, "queued", 60.0)], {41321206783: 0}, monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30"])
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "41321206783" in out, out
    assert "ZERO jobs" in out, out
    assert "engine-build" in out, out


def test_a_run_with_jobs_is_not_flagged(tmp_path, monkeypatch, capsys):
    """A queued run that DID instantiate jobs (the queued_run_alarm domain) is not this detector's."""
    _gh_stub(tmp_path, [_run(999, "queued", 60.0)], {999: 5}, monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30"])
    assert rc == 0, capsys.readouterr().out


def test_a_zero_job_run_behind_a_holder_that_has_jobs_is_not_flagged(tmp_path, monkeypatch, capsys):
    """A zero-job run QUEUED behind an in_progress sibling that DID instantiate jobs (the #917
    serialisation case) is waiting its turn, not short of runners — #1704's 6/6-false-positive class
    must not be filed as "no runner matched".
    """
    _gh_stub(
        tmp_path,
        [
            # an in_progress sibling of the SAME (workflow, branch) genuinely holds the group:
            # its jobs are running, so the later dispatch is queueing, not stranded
            _run(41420879842, "in_progress", 60.0),
            _run(41763202522, "queued", 60.0),
        ],
        {41420879842: 3, 41763202522: 0}, monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30"])
    out = capsys.readouterr().out
    assert rc == 0, out
    assert "41763202522" not in out, out
    assert "1 zero-job row(s) queued-behind (#1704)" in out, out


def test_a_zero_job_run_behind_a_zero_job_sibling_is_stranded(tmp_path, monkeypatch, capsys):
    """Issue #5889: an `in_progress` sibling with ZERO jobs is not holding the group — it never got a
    runner. Measured 2026-12-04 at main 0d2e69e0e9: engine-build runs 47301348492/47301503725 frozen
    at 08:52:40Z/09:05:19Z with an empty jobs array, eight dispatches created 10:04:13Z-10:07:46Z
    still `pending` behind them, and the gate printed the benign line. Both are findings now.
    """
    _gh_stub(
        tmp_path,
        [
            _run(47301348492, "in_progress", 150.0),
            _run(47312978143, "pending", 78.0),
        ],
        {47301348492: 0, 47312978143: 0}, monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30"])
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "2 run(s) pending/queued longer than 30 minutes with ZERO jobs" in out, out
    assert "47312978143" in out, out
    assert "47301348492" in out, out
    assert "looked through as holders" in out, out


def test_a_zero_job_run_behind_a_fresh_zero_job_sibling_is_still_queued(tmp_path, monkeypatch, capsys):
    """The #1704 protection survives the #5889 fix: a sibling that has not yet got a runner but is
    only minutes old still holds the group. A young dispatch is queueing, not a zombie — filing it as
    "no runner matched the labels" is exactly the six-false-positive class (#1473/#1536/#1569)."""
    _gh_stub(tmp_path, [_run(1, "in_progress", 5.0), _run(2, "pending", 60.0)],
             {1: 0, 2: 0}, monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30"])
    out = capsys.readouterr().out
    assert rc == 0, out
    assert "run 2" not in out, out
    assert "1 zero-job row(s) queued-behind (#1704)" in out, out


def test_the_holder_test_reads_each_run_once(tmp_path, monkeypatch, capsys):
    """The holder test must not double-read (issue #5889): a run that is both a holder candidate and a
    stranded candidate has its job count served from the cache, so each run id is fetched once."""
    calls = tmp_path / "calls.txt"
    calls.write_text("")
    _gh_stub(tmp_path, [_run(1, "in_progress", 120.0), _run(2, "pending", 120.0)],
             {1: 0, 2: 0}, monkeypatch, calls=calls)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30"])
    out = capsys.readouterr().out
    assert rc == 1, out
    # run 1 is read once while classifying run 2, then its cached count answers its own candidacy;
    # run 2 is read once. Without the cache this would be ["1", "1", "2"].
    assert calls.read_text().split() == ["1", "2"], calls.read_text()


def test_the_verdict_reports_the_classification_counts(tmp_path, monkeypatch, capsys):
    """A green run of the gate is evidence, not silence (issue #5036): the summary names how many rows
    the scan read across the statuses GitHub emits and how each zero-job row was classified."""
    _gh_stub(tmp_path, [_run(1, "in_progress", 300.0), _run(2, "pending", 120.0)],
             {1: 0, 2: 0}, monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30"])
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "scanned 2 run(s)" in out, out
    assert "0 zero-job row(s) queued-behind (#1704)" in out, out
    assert "2 stranded (#1410)" in out, out
    assert "1 in_progress run(s) instantiated ZERO jobs" in out, out


def test_a_zero_job_run_with_pending_status_is_flagged(tmp_path, monkeypatch, capsys):
    """The #5036 gap closed: GitHub spells a not-yet-started dispatch `pending`, not `queued`. The
    21 engine-build dispatches stranded at head e8676e4f (PR #5013) sit `pending` with zero jobs;
    a scan of `queued`/`in_progress` never fetches them at all."""
    _gh_stub(tmp_path, [_run(46970321909, "pending", 120.0)], {46970321909: 0}, monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30"])
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "46970321909" in out, out
    assert "ZERO jobs" in out, out


def test_a_pending_run_behind_a_holder_that_has_jobs_is_queued_not_stranded(tmp_path, monkeypatch, capsys):
    """The #1704 discriminator applies to `pending` too: when the same (workflow, branch) pair is
    actually RUNNING — jobs instantiated — the zero-job row behind it is queue-behind (#917
    serialisation), not a missing runner."""
    _gh_stub(
        tmp_path,
        [_run(46957930723, "in_progress", 300.0), _run(46970339738, "pending", 120.0)],
        {46957930723: 4, 46970339738: 0}, monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30"])
    out = capsys.readouterr().out
    assert rc == 0, out
    assert "46970339738" not in out, out
    assert "46957930723" not in out, out


def test_a_run_surfaced_by_two_status_filters_is_classified_once(tmp_path, monkeypatch, capsys):
    """Widening the status fetch must not double-count: a run id reported by two filters is
    classified once, so it appears once in the report."""
    _gh_stub(tmp_path, [_run(777, "queued", 60.0), _run(777, "pending", 60.0)], {777: 0}, monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30"])
    out = capsys.readouterr().out
    assert rc == 1, out
    assert out.count("run 777") == 1, out


def test_a_zero_job_run_on_a_different_branch_is_not_queued_behind(tmp_path, monkeypatch, capsys):
    """The discriminator keys on (workflow, branch): an in_progress sibling on ANOTHER branch does not
    hold this run's group, so a same-workflow zero-job run on its own branch is still stranded.
    """
    r = _run(501, "queued", 60.0); r["headBranch"] = "fix/other"
    s = _run(502, "in_progress", 5.0); s["headBranch"] = "main"
    _gh_stub(tmp_path, [r, s], {501: 0, 502: 0}, monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30"])
    out = capsys.readouterr().out
    assert "run 501" in out, out  # not queued behind main's sibling → stranded on its own branch


def test_a_zero_job_run_younger_than_the_threshold_is_not_flagged(tmp_path, monkeypatch):
    """A zero-job run younger than the threshold is not yet a stall."""
    _gh_stub(tmp_path, [_run(111, "in_progress", 5.0)], {111: 0}, monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30"])
    assert rc == 0


def _gh_stub_with_issues(tmp_path: Path, open_issues: list[dict], jobs_total: dict[str, int],
                         monkeypatch) -> Path:
    """A gh answering run list/view + issue list, so delivery dedupe runs for real."""
    bindir = tmp_path / "bin"; bindir.mkdir(exist_ok=True)
    scenario = tmp_path / "sc.json"
    jobs_reply = {str(rid): {"jobs": [{"name": f"j{n}", "status": "in_progress"} for n in range(total)]}
                  for rid, total in jobs_total.items()}
    scenario.write_text(json.dumps({"issues": open_issues, "jobs_reply": jobs_reply}))
    gh = bindir / "gh"
    gh.write_text(f"""#!/usr/bin/env python3
import json, pathlib, sys
sc = json.loads(pathlib.Path("{scenario}").read_text())
a = sys.argv[1:]
if a[:2] == ["run", "list"]:
    st = a[a.index("--status") + 1]
    runs = [r for r in [{{"databaseId": 7, "workflowName": "w", "headBranch": "m",
                          "headSha": "f41685f3bd53f41685f3bd53f41", "createdAt": "2026-11-01T00:00:00Z",
                          "url": "u", "status": "queued"}}] if r.get("status") == st]
    print(json.dumps(runs)); sys.exit(0)
if a[:2] == ["run", "view"]:
    print(json.dumps(sc["jobs_reply"].get(a[2], {{"jobs": []}}))); sys.exit(0)
if a[:2] == ["issue", "list"]:
    print(json.dumps(sc["issues"])); sys.exit(0)
if a[:2] == ["issue", "create"]:
    print("https://github.com/x/issues/999"); sys.exit(0)
print("UNHANDLED " + " ".join(a), file=sys.stderr); sys.exit(9)
""")
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}:{__import__('os').environ['PATH']}")
    return gh


def test_file_does_not_double_report_a_run_already_flagged(tmp_path, monkeypatch):
    """--file skips a run whose open issue already carries the zero-job-pending marker (idempotent)."""
    _gh_stub_with_issues(
        tmp_path,
        [{"body": "something <!-- zero-job-pending: run 7 -->"}],
        {"7": 0}, monkeypatch)
    # render is only reached via main; call file_one_issue directly to assert the dedupe
    r = {"run": 7, "workflow": "w", "branch": "m", "head": "f41685f3bd53",
         "created": "2026-11-01T00:00:00Z", "minutes": 60.0}
    why = czp.file_one_issue("asimov-agent/llgenie", r, "body")
    assert why == "", why  # already reported → no double-file, no error


def _gh_stub_recorded(tmp_path: Path, runs: list[dict], jobs_total: dict[int, int],
                      open_issues: list[dict], monkeypatch,
                      jobs_second: dict[int, int] | None = None,
                      cancel_errors: dict[int, str] | None = None,
                      issue_create_error: str | None = None,
                      prs: list[dict] | None = None) -> tuple[Path, Path]:
    """A `gh` answering run list/view, issue list/create, `run cancel` AND `api .../check-runs POST`,
    logging each delivery event to events.json so the guard can assert exact POST counts.

    `jobs_second` makes a run's SECOND `run view` (the re-read `cancel_stranded` does at the moment of
    cancelling) answer with a different job count than the first — the test seam for "a runner finally
    arrived between classification and cancel". `cancel_errors` makes `run cancel <rid>` fail with the
    given stderr (the "already completed" race arm)."""
    bindir = tmp_path / "bin"; bindir.mkdir(exist_ok=True)
    scenario = tmp_path / "sc.json"
    jobs_reply = {str(rid): {"jobs": [{"name": f"j{n}", "status": "in_progress"} for n in range(total)]}
                  for rid, total in jobs_total.items()}
    scenario.write_text(json.dumps(
        {"runs": runs, "jobs_reply": jobs_reply, "issues": open_issues or [],
         "prs": prs or [],
         "views": {},
         "jobs_second": {str(k): v for k, v in (jobs_second or {}).items()},
         "cancel_errors": {str(k): v for k, v in (cancel_errors or {}).items()},
         "issue_create_error": issue_create_error}))
    events = tmp_path / "events.json"
    events.write_text("[]")
    gh = bindir / "gh"
    gh.write_text(f"""#!/usr/bin/env python3
import json, pathlib, sys
sc = json.loads(pathlib.Path("{scenario}").read_text())
events = pathlib.Path("{events}")
a = sys.argv[1:]
def log(ev):
    cur = json.loads(events.read_text())
    cur.append(ev); events.write_text(json.dumps(cur))
if a[:2] == ["run", "list"]:
    st = a[a.index("--status") + 1]
    runs = [r for r in sc["runs"] if r.get("status") == st]
    print(json.dumps(runs)); sys.exit(0)
if a[:2] == ["pr", "list"]:
    print(json.dumps(sc.get("prs", []))); sys.exit(0)
if a[:2] == ["run", "view"]:
    views = sc.setdefault("views", {{}})
    n = views.get(a[2], 0) + 1
    views[a[2]] = n
    pathlib.Path("{scenario}").write_text(json.dumps(sc))  # each gh call is a new process: persist the counter
    if n >= 2 and a[2] in sc.get("jobs_second", {{}}):
        t = sc["jobs_second"][a[2]]
        jr = {{"jobs": [{{"name": "s" + str(i), "status": "in_progress"}} for i in range(t)]}}
        print(json.dumps(jr)); sys.exit(0)
    print(json.dumps(sc["jobs_reply"].get(a[2], {{"jobs": []}}))); sys.exit(0)
if a[:2] == ["run", "cancel"]:
    log("run_cancel:" + a[2])
    err = sc.get("cancel_errors", {{}}).get(a[2])
    if err:
        print(err, file=sys.stderr); sys.exit(1)
    # a successful cancel leaves the queue list: the run's status becomes completed, so the sweep's
    # after-read measures the depth it actually cleared (#5057).
    for r in sc["runs"]:
        if str(r.get("databaseId")) == a[2]:
            r["status"] = "completed"
    pathlib.Path("{scenario}").write_text(json.dumps(sc))
    print("Cancelled run " + a[2]); sys.exit(0)
if a[:2] == ["issue", "list"]:
    print(json.dumps(sc["issues"])); sys.exit(0)
if a[:2] == ["issue", "create"]:
    log("issue_create:" + json.dumps(a))
    if sc.get("issue_create_error"):
        print(sc["issue_create_error"], file=sys.stderr); sys.exit(1)
    print("https://github.com/x/issues/999"); sys.exit(0)
if a[0] == "api" and any("check-runs" in x for x in a):
    # POST head_sha is in --input file; log the check-run POST
    infile = a[a.index("--input") + 1]
    log("check_runs_post:" + pathlib.Path(infile).read_text()); sys.exit(0)
if a[0] == "api" and "/issues/" in " ".join(a):
    infile = a[a.index("--input") + 1] if "--input" in a else None
    log("issue_patch:" + " ".join(a) + "|" + (pathlib.Path(infile).read_text() if infile else ""))
    print("{{}}"); sys.exit(0)
print("UNHANDLED " + " ".join(a), file=sys.stderr); sys.exit(9)
""")
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}:{__import__('os').environ['PATH']}")
    return gh, events


def _events(events: Path) -> list[str]:
    return json.loads(events.read_text())


def test_stranded_zero_job_run_is_filed_once_and_forced_red(tmp_path, monkeypatch, capsys):
    """Prove-the-guard, stranded arm: a zero-job run on a FREE group is filed ONE deduped issue AND its
    head is pushed to a `ci-verdict` FAILURE check-run (conclusion=failure), so it is RED instead of an
    eternal pending. The call counts ARE the guard: exactly one issue create + exactly one check-runs POST.
    """
    gh, events = _gh_stub_recorded(
        tmp_path, [_run(41321206783, "queued", 60.0)], {41321206783: 0}, open_issues=[], monkeypatch=monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30", "--file"])
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "41321206783" in out, out
    events_l = _events(events)
    issue_creates = [e for e in events_l if e.startswith("issue_create")]
    red_posts = [e for e in events_l if e.startswith("check_runs_post")]
    assert len(issue_creates) == 1, events_l      # exactly-one deduped issue
    assert len(red_posts) == 1, events_l          # exactly-one forced RED check-run
    payload = json.loads(red_posts[0].split(":", 1)[1])
    assert payload["conclusion"] == "failure", payload  # the ci-verdict RED mapping
    assert payload["head_sha"].startswith("f41685f3"), payload
    assert payload["name"] == "ci-verdict", payload


def test_queued_behind_zero_job_run_is_never_filed_or_forced_red(tmp_path, monkeypatch, capsys):
    """Prove-the-guard, benign arm: a zero-job run QUEUED behind a held group (#917 serialisation) is NOT
    the fault — --file must neither create an issue NOR post a RED check-run for it.
    """
    holder = _run(41420879842, "in_progress", 5.0)   # holds the group; short of threshold (not itself a stall)
    queued = _run(41763202522, "queued", 60.0)
    gh, events = _gh_stub_recorded(
        tmp_path, [holder, queued], {41420879842: 29, 41763202522: 0}, open_issues=[], monkeypatch=monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30", "--file"])
    out = capsys.readouterr().out
    assert rc == 0, out                              # benign — no stranded run to deliver
    assert "filed 1 deduped" not in out, out
    assert "forced 1 stranded" not in out, out
    events_l = _events(events)
    assert not any(e.startswith("issue_create") for e in events_l), events_l
    assert not any(e.startswith("check_runs_post") for e in events_l), events_l


def test_a_github_read_failure_is_exit_2(tmp_path, monkeypatch):
    """An unreadable answer is UNKNOWN, never clean (mirror the queued-runs doctrine)."""
    gh = _gh_stub(tmp_path, [], {}, monkeypatch)
    # make gh fail entirely
    gh.write_text("#!/usr/bin/env python3\nimport sys\nprint('boom', file=sys.stderr); sys.exit(1)\n")
    rc = czp.main(["--repo", "asimov-agent/llgenie"])
    assert rc == 2


def test_both_statuses_are_scanned(tmp_path, monkeypatch, capsys):
    """A zero-job run can report `queued` OR `in_progress` — scan BOTH (the queued-alarm lesson)."""
    q = _run(1, "queued", 60.0); q["headBranch"] = "main"
    i = _run(2, "in_progress", 60.0); i["headBranch"] = "fix/other"
    _gh_stub(tmp_path, [q, i], {1: 0, 2: 0}, monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30"])
    out = capsys.readouterr().out
    assert rc == 1, out  # both zero-job runs past threshold are named (distinct branches → both stranded)
    assert "run 1" in out and "run 2" in out, out


# --cancel-stranded: naming a zombie is not clearing it (issue #1410 completion, 2026-11-12).
# The already-filed dedupe guards FILING only: a run named yesterday is still a zero-job zombie
# today, GitHub never evicts it, and the queue starves live work behind it.

def test_cancel_stranded_clears_an_already_named_zombie_without_re_naming(tmp_path, monkeypatch, capsys):
    """The 2026-11-12 pattern: five runs named 08:23Z (issues #2520-#2525) were STILL `queued` with
    zero jobs at 12:19Z because every later monitor run skipped them (marker present) and nothing
    cancelled them. --cancel-stranded must CANCEL the already-named run too, while the dedupe still
    refuses to re-file it or re-post its RED check."""
    r7 = _run(7, "queued", 60.0); r7["headBranch"] = "feat/a"    # fresh stranded: named AND cleared
    r9 = _run(9, "queued", 120.0); r9["headBranch"] = "feat/b"   # named yesterday: cleared only
    gh, events = _gh_stub_recorded(
        tmp_path, [r7, r9], {7: 0, 9: 0},
        open_issues=[{"body": "named yesterday <!-- zero-job-pending: run 9 -->"}],
        monkeypatch=monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30", "--file", "--cancel-stranded"])
    out = capsys.readouterr().out
    assert rc == 1, out
    ev = _events(events)
    cancels = sorted(e.split(":", 1)[1] for e in ev if e.startswith("run_cancel"))
    assert cancels == ["7", "9"], ev                                # BOTH cleared, the named one too
    assert sum(1 for e in ev if e.startswith("issue_create")) == 1, ev    # only the unnamed run gets an issue
    assert sum(1 for e in ev if e.startswith("check_runs_post")) == 1, ev  # RED forced once, for run 7
    assert "cancelled 2 stranded" in out, out
    assert "filed 1 deduped" in out, out
    create = json.loads([e for e in ev if e.startswith("issue_create")][0].split(":", 1)[1])
    body = create[create.index("--body") + 1]
    assert "has **already been cancelled**" in body, body[:400]  # body states the real outcome


def test_cancel_skips_a_run_whose_runner_arrived_between_classification_and_cancel(tmp_path, monkeypatch, capsys):
    """The cancel safety gate: classification said stranded (zero jobs at scan); at the moment of
    cancelling the re-read finds jobs instantiated — a runner finally arrived. A LIVE run is never
    cancelled (the #1822/#1823 class); the skip is reported loudly and the run is still named."""
    r = _run(7, "queued", 60.0); r["headBranch"] = "feat/a"
    gh, events = _gh_stub_recorded(tmp_path, [r], {7: 0}, open_issues=[], monkeypatch=monkeypatch,
                                   jobs_second={7: 2})
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30", "--file", "--cancel-stranded"])
    out = capsys.readouterr().out
    assert rc == 1, out
    ev = _events(events)
    assert not any(e.startswith("run_cancel") for e in ev), ev      # never kill a live compile
    assert "skipped 1 (jobs instantiated since classification)" in out, out
    assert "cancel skipped: run 7: 2 job(s) instantiated" in out, out
    assert sum(1 for e in ev if e.startswith("issue_create")) == 1, ev  # still named; body states the skip
    create = json.loads([e for e in ev if e.startswith("issue_create")][0].split(":", 1)[1])
    body = create[create.index("--body") + 1]
    assert "the monitor's cancel was **skipped**" in body, body[:400]


def test_cancel_stranded_never_touches_a_queued_behind_run(tmp_path, monkeypatch, capsys):
    """#1704's discriminator holds for cancelling too: a zero-job run QUEUED behind an in_progress
    sibling that DID instantiate jobs is waiting its turn — it is neither filed nor cancelled.
    Cancel-only mode (--cancel-stranded without --file) files nothing at all."""
    holder = _run(210, "in_progress", 60.0)                  # a REAL holder: its jobs are running
    behind = _run(211, "queued", 60.0)                       # same wf+branch → waiting, never touched
    other = _run(213, "queued", 60.0); other["headBranch"] = "fix/other"
    gh, events = _gh_stub_recorded(tmp_path, [holder, behind, other],
                                   {210: 3, 211: 0, 213: 0}, open_issues=[], monkeypatch=monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30", "--cancel-stranded"])
    out = capsys.readouterr().out
    assert rc == 1, out
    ev = _events(events)
    cancels = sorted(int(e.split(":", 1)[1]) for e in ev if e.startswith("run_cancel"))
    assert cancels == [213], ev                              # 211 is never on the cancel list
    assert not any("211" in e for e in ev), ev
    assert not any(e.startswith("issue_create") for e in ev), ev  # cancel-only files nothing
    assert "cancelled 1 stranded" in out, out


def test_cancel_stranded_clears_a_zombie_holder_and_the_run_behind_it(tmp_path, monkeypatch, capsys):
    """Issue #5889, the measured engine-build storm: the `in_progress` sibling has ZERO jobs, so it
    holds nothing — both it and the dispatch queued behind it are stranded and both get cancelled."""
    zombie = _run(47301348492, "in_progress", 150.0)
    stranded = _run(47312978143, "pending", 78.0)
    gh, events = _gh_stub_recorded(tmp_path, [zombie, stranded],
                                   {47301348492: 0, 47312978143: 0}, open_issues=[],
                                   monkeypatch=monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30", "--cancel-stranded"])
    out = capsys.readouterr().out
    assert rc == 1, out
    ev = _events(events)
    cancels = sorted(int(e.split(":", 1)[1]) for e in ev if e.startswith("run_cancel"))
    assert cancels == [47301348492, 47312978143], ev
    assert "looked through as holders" in out, out


def test_cancel_refusal_retires_the_run_with_a_record_and_clears_the_gate(tmp_path, monkeypatch, capsys):
    """Zombie retirement (issue #2600): GitHub answers `run cancel` with 'already completed' while the
    run LIST row stays `queued` forever (measured on 43096752613/43098130674: REST queued, cancel
    refuses 'completed', delete 403). The refusal confirms conclusion: the run is RETIRED with a
    deduped retirement record (marker `zero-job-zombie-retired`), never filed stranded, never forced
    RED — and when every candidate retired, the gate exits 0. This is what makes 'the same run is
    never reported a second time' (#2588's criterion) mechanically true."""
    r = _run(7, "queued", 1600.0); r["headBranch"] = "feat/a"
    gh, events = _gh_stub_recorded(
        tmp_path, [r], {7: 0}, open_issues=[], monkeypatch=monkeypatch,
        cancel_errors={7: "run 7 cannot be cancelled. The run has already completed."})
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30", "--file", "--cancel-stranded"])
    cap = capsys.readouterr()
    assert rc == 0, cap.out + cap.err          # confirmed-concluded + record on file → gate clears
    assert "DELIVERY FAILED" not in cap.out + cap.err, cap.out + cap.err
    assert "1 confirmed-concluded run(s) retired" in cap.out, cap.out
    ev = _events(events)
    assert any(e.startswith("run_cancel") for e in ev), ev          # truth-probe attempted
    creates = [e for e in ev if e.startswith("issue_create")]
    assert len(creates) == 1, ev                                    # exactly one retirement record
    assert not any(e.startswith("check_runs_post") for e in ev), ev  # a concluded run is not forced RED
    create = json.loads(creates[0].split(":", 1)[1])
    body = create[create.index("--body") + 1]
    assert "<!-- zero-job-zombie-retired: run 7 -->" in body, body[:400]
    assert "batch-retired" in create[create.index("--title") + 1], create
    assert body.startswith("<!-- zero-job-retirement-batch -->"), body[:80]  # one record per class


def test_a_retired_run_is_never_counted_again(tmp_path, monkeypatch, capsys):
    """Read-only scan, one week later: the phantom list row still says `queued`, but its retirement
    marker is on an issue (open OR closed). The scan names it zombie-retired, counts no finding,
    spends no cancel, files nothing, and exits 0 — the gate clears for good (issue #2600)."""
    r = _run(9, "queued", 1600.0); r["headBranch"] = "feat/b"
    gh, events = _gh_stub_recorded(
        tmp_path, [r], {9: 0},
        open_issues=[{"body": "retired earlier <!-- zero-job-zombie-retired: run 9 -->"}],
        monkeypatch=monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30"])
    out = capsys.readouterr().out
    assert rc == 0, out
    assert "zombie-retired 1 run(s)" in out, out
    assert "run 9" in out, out
    assert "ZERO jobs" not in out, out          # not counted as a finding
    ev = _events(events)
    assert not any(e.startswith(("run_cancel", "issue_create", "check_runs_post")) for e in ev), ev


def test_live_starvation_stays_red_alongside_a_retired_zombie(tmp_path, monkeypatch, capsys):
    """The retirement must not soften the alarm: a NEW stranded run in the same scan is cancelled,
    filed and forced RED as before (rc 1), while the marker-retired zombie is only named."""
    live = _run(7, "queued", 60.0); live["headBranch"] = "feat/a"
    zombie = _run(9, "queued", 1600.0); zombie["headBranch"] = "feat/b"
    gh, events = _gh_stub_recorded(
        tmp_path, [live, zombie], {7: 0, 9: 0},
        open_issues=[{"body": "retired <!-- zero-job-zombie-retired: run 9 -->"}],
        monkeypatch=monkeypatch)
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30", "--file", "--cancel-stranded"])
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "zombie-retired 1 run(s)" in out, out
    assert "cancelled 1 stranded" in out, out
    ev = _events(events)
    cancels = [e.split(":", 1)[1] for e in ev if e.startswith("run_cancel")]
    assert cancels == ["7"], ev                                       # the zombie is never re-cancelled
    assert sum(1 for e in ev if e.startswith("issue_create")) == 1, ev  # only the live run is filed
    assert sum(1 for e in ev if e.startswith("check_runs_post")) == 1, ev  # RED only for the live head


def test_a_retirement_record_that_fails_to_land_keeps_the_gate_loud(tmp_path, monkeypatch, capsys):
    """Delivery stays loud (#294): a confirmed-concluded run whose retirement issue fails is a
    DELIVERY FAILED exit 3 — the gate never greens on an unrecorded confirmation."""
    r = _run(7, "queued", 1600.0); r["headBranch"] = "feat/a"
    gh, events = _gh_stub_recorded(
        tmp_path, [r], {7: 0}, open_issues=[], monkeypatch=monkeypatch,
        cancel_errors={7: "run 7 cannot be cancelled. The run has already completed."},
        issue_create_error="issues: rate limit exceeded")
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30", "--file", "--cancel-stranded"])
    cap = capsys.readouterr()
    assert rc == 3, cap.out + cap.err
    assert "DELIVERY FAILED" in cap.err, cap.err
    assert "retirement batch issue failed" in cap.err, cap.err


# --------------------------------------------------------------------------- dead-head sweep (#5055)

LIVE = "aaaa1111aaaa1111aaaa1111aaaa1111aaaa1111"
DEAD = "bbbb2222bbbb2222bbbb2222bbbb2222bbbb2222"


def _producer_run(rid: int, status: str, minutes: float, branch: str, sha: str) -> dict:
    r = _run(rid, status, minutes)
    r["workflowName"] = "engine-build"
    r["headBranch"] = branch
    r["headSha"] = sha
    return r


def test_dead_head_rows_are_the_queued_rows_whose_sha_is_not_the_live_pr_head():
    """Pure predicate: a queued dispatch whose head sha differs from the OPEN PR's head is dead; the
    live head, a branch with no open PR, and a row with no sha are never swept (#5055)."""
    rows = [{"run": 1, "branch": "fix/a", "head_sha": DEAD},
            {"run": 2, "branch": "fix/a", "head_sha": LIVE},
            {"run": 3, "branch": "main", "head_sha": DEAD},
            {"run": 4, "branch": "fix/b", "head_sha": ""}]
    dead = czp.dead_head_rows(rows, {"fix/a": LIVE})
    assert [r["run"] for r in dead] == [1], dead


def test_a_dead_head_dispatch_is_cancelled_even_when_a_live_head_run_holds_the_group(tmp_path, monkeypatch, capsys):
    """A queued dispatch parked on a superseded head is swept and cancelled even though the live-head
    run still holds the concurrency group (so it is NOT stranded). Sweep cancels exactly the dead ones.
    """
    holder = _producer_run(10, "in_progress", 10.0, "fix/a", LIVE)
    dead = _producer_run(11, "pending", 120.0, "fix/a", DEAD)
    live = _producer_run(12, "pending", 40.0, "fix/a", LIVE)
    gh, events = _gh_stub_recorded(tmp_path, [holder, dead, live],
                                   {10: 1, 11: 0, 12: 0}, open_issues=[], monkeypatch=monkeypatch,
                                   prs=[{"headRefName": "fix/a", "headRefOid": LIVE}])
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30", "--sweep-dead-heads",
                   "--sweep-workflow", "engine-build"])
    out = capsys.readouterr().out
    assert rc == 0, out                                   # nothing stranded: the group is held
    assert "dead-head sweep: engine-build queue 2 queued -> 1 queued" in out, out
    assert "1 queued dispatch(es) parked on a superseded head" in out, out
    assert "run 11" in out and "-> cancelled" in out, out
    assert "run 12" not in out, out                       # the live head is never swept
    cancels = [e.split(":", 1)[1] for e in _events(events) if e.startswith("run_cancel")]
    assert cancels == ["11"], cancels


def test_the_sweep_verdict_names_the_queue_depth_it_found_and_left(tmp_path, monkeypatch, capsys):
    """Issue #5057: a clock pass is only trend evidence if the line names the depth before the
    cancels and the depth re-read after them — both numbers, in one line."""
    holder = _producer_run(10, "in_progress", 10.0, "fix/a", LIVE)
    dead1 = _producer_run(11, "pending", 120.0, "fix/a", DEAD)
    dead2 = _producer_run(12, "queued", 90.0, "fix/a", DEAD)
    live = _producer_run(13, "pending", 40.0, "fix/a", LIVE)
    gh, events = _gh_stub_recorded(tmp_path, [holder, dead1, dead2, live],
                                   {10: 1, 11: 0, 12: 0, 13: 0}, open_issues=[], monkeypatch=monkeypatch,
                                   prs=[{"headRefName": "fix/a", "headRefOid": LIVE}])
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30", "--sweep-dead-heads",
                   "--sweep-workflow", "engine-build"])
    out = capsys.readouterr().out
    assert rc == 0, out
    assert "queue 3 queued -> 1 queued" in out, out      # 3 queued rows before, 1 live head left
    assert "2 queued dispatch(es) parked on a superseded head" in out, out


def test_the_after_count_is_a_re_read_not_arithmetic_when_a_cancel_races_a_conclusion(tmp_path, monkeypatch, capsys):
    """A cancel refused as 'already completed' leaves the row in the queue list (#2600), so the
    after-count still counts it — the sweep cannot claim depth it did not clear."""
    dead = _producer_run(11, "pending", 120.0, "fix/a", DEAD)
    holder = _producer_run(10, "in_progress", 10.0, "fix/a", LIVE)
    gh, events = _gh_stub_recorded(tmp_path, [holder, dead], {10: 1, 11: 0}, open_issues=[],
                                   monkeypatch=monkeypatch,
                                   prs=[{"headRefName": "fix/a", "headRefOid": LIVE}],
                                   cancel_errors={11: "run 11 has already completed."})
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30", "--sweep-dead-heads",
                   "--sweep-workflow", "engine-build"])
    out = capsys.readouterr().out
    assert rc == 0, out
    assert "queue 1 queued -> 1 queued" in out, out      # nothing was cleared, and the line says so


def test_a_dead_head_dispatch_whose_runner_instantiated_jobs_is_skipped_not_cancelled(tmp_path, monkeypatch, capsys):
    """The safety rule (#1822/#1823) survives the sweep: a dispatch that got jobs is skipped, never killed."""
    holder = _producer_run(10, "in_progress", 10.0, "fix/a", LIVE)
    dead = _producer_run(11, "pending", 120.0, "fix/a", DEAD)
    gh, events = _gh_stub_recorded(tmp_path, [holder, dead],
                                   {10: 1, 11: 4}, open_issues=[], monkeypatch=monkeypatch,
                                   prs=[{"headRefName": "fix/a", "headRefOid": LIVE}])
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30", "--sweep-dead-heads",
                   "--sweep-workflow", "engine-build"])
    out = capsys.readouterr().out
    assert rc == 0, out
    assert "run 11" in out and "-> skipped" in out, out
    assert not any(e.startswith("run_cancel") for e in _events(events)), _events(events)


def test_a_dead_head_cancel_racing_a_conclusion_is_reported_as_already_not_a_failure(tmp_path, monkeypatch, capsys):
    """GitHub's benign refusal during a sweep is the run's end state, not a delivery failure (#2600)."""
    holder = _producer_run(10, "in_progress", 10.0, "fix/a", LIVE)
    dead = _producer_run(11, "pending", 120.0, "fix/a", DEAD)
    gh, events = _gh_stub_recorded(tmp_path, [holder, dead],
                                   {10: 1, 11: 0}, open_issues=[], monkeypatch=monkeypatch,
                                   prs=[{"headRefName": "fix/a", "headRefOid": LIVE}],
                                   cancel_errors={11: "run 11 has already completed."})
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30", "--sweep-dead-heads",
                   "--sweep-workflow", "engine-build"])
    cap = capsys.readouterr()
    assert rc == 0, cap.out + cap.err
    assert "run 11" in cap.out and "-> already" in cap.out, cap.out
    assert "DELIVERY FAILED" not in cap.err, cap.err


def test_a_dead_head_cancel_that_genuinely_fails_keeps_the_gate_loud(tmp_path, monkeypatch, capsys):
    """A refused cancel (not a benign race) is a delivery failure: exit 3, named on stderr (#294)."""
    holder = _producer_run(10, "in_progress", 10.0, "fix/a", LIVE)
    dead = _producer_run(11, "pending", 120.0, "fix/a", DEAD)
    gh, events = _gh_stub_recorded(tmp_path, [holder, dead],
                                   {10: 1, 11: 0}, open_issues=[], monkeypatch=monkeypatch,
                                   prs=[{"headRefName": "fix/a", "headRefOid": LIVE}],
                                   cancel_errors={11: "HTTP 403: forbidden"})
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30", "--sweep-dead-heads",
                   "--sweep-workflow", "engine-build"])
    cap = capsys.readouterr()
    assert rc == 3, cap.out + cap.err
    assert "DELIVERY FAILED" in cap.err, cap.err
    assert "dead-head sweep" in cap.out, cap.out


def test_the_sweep_never_runs_without_the_knob(tmp_path, monkeypatch, capsys):
    """Backward compatible: without SWEEP=1 no `pr list` is read and no sweep roster is printed — the
    stranded lane behaves exactly as before (#1410)."""
    dead = _producer_run(11, "pending", 120.0, "fix/a", DEAD)
    gh, events = _gh_stub_recorded(tmp_path, [dead], {11: 0}, open_issues=[], monkeypatch=monkeypatch,
                                   prs=[{"headRefName": "fix/a", "headRefOid": LIVE}])
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30"])
    out = capsys.readouterr().out
    assert rc == 1, out                                  # stranded: it held no group
    assert "dead-head sweep" not in out, out
    assert not any(e.startswith("run_cancel") for e in _events(events)), _events(events)

def test_two_confirmed_phantoms_are_recorded_in_one_issue(tmp_path, monkeypatch, capsys):
    """Issue #6547: one scan that confirms 27 phantoms must file 27 ROWS, not 27 issues. Two runs
    whose cancel answers 'already completed' land as two marker-carrying rows in a single body."""
    r1 = _run(11, "queued", 1600.0); r1["headBranch"] = "feat/a"
    r2 = _run(12, "queued", 1700.0); r2["headBranch"] = "feat/b"
    gh, events = _gh_stub_recorded(
        tmp_path, [r1, r2], {11: 0, 12: 0}, open_issues=[], monkeypatch=monkeypatch,
        cancel_errors={11: "run 11 cannot be cancelled. The run has already completed.",
                       12: "run 12 cannot be cancelled. The run has already completed."})
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30", "--file", "--cancel-stranded"])
    cap = capsys.readouterr()
    assert rc == 0, cap.out + cap.err
    ev = _events(events)
    creates = [e for e in ev if e.startswith("issue_create")]
    assert len(creates) == 1, ev          # ONE retirement issue for two runs
    body = json.loads(creates[0].split(":", 1)[1])
    body = body[body.index("--body") + 1]
    assert "<!-- zero-job-zombie-retired: run 11 -->" in body and \
           "<!-- zero-job-zombie-retired: run 12 -->" in body, body[:600]
    assert body.count("## Technical") == 1, body[:600]


def test_a_later_scan_appends_to_the_batch_instead_of_recreating_it(tmp_path, monkeypatch, capsys):
    """The batch is memory. Run 11 is already recorded in the open batch issue; run 13 is new — the
    scan PATCHes the batch (one append) and creates nothing (issue #6547)."""
    batch_body = ("<!-- zero-job-retirement-batch -->\n\n## Technical\n\n"
                  "- retired: run 11 <!-- zero-job-zombie-retired: run 11 -->\n")
    r11 = _run(11, "queued", 1600.0); r11["headBranch"] = "feat/a"
    r13 = _run(13, "queued", 1600.0); r13["headBranch"] = "feat/b"
    gh, events = _gh_stub_recorded(
        tmp_path, [r11, r13], {11: 0, 13: 0},
        open_issues=[{"number": 900, "body": batch_body}], monkeypatch=monkeypatch,
        cancel_errors={11: "run 11 cannot be cancelled. The run has already completed.",
                       13: "run 13 cannot be cancelled. The run has already completed."})
    rc = czp.main(["--repo", "asimov-agent/llgenie", "--minutes", "30", "--file", "--cancel-stranded"])
    cap = capsys.readouterr()
    assert rc == 0, cap.out + cap.err
    ev = _events(events)
    assert not any(e.startswith("issue_create") for e in ev), ev      # the batch is reused
    patches = [e for e in ev if e.startswith("issue_patch")]
    assert len(patches) == 1, ev
    assert "repos/asimov-agent/llgenie/issues/900" in patches[0], patches[0]
    assert "<!-- zero-job-zombie-retired: run 13 -->" in patches[0], patches[0][:400]


def test_the_batch_rows_are_readable_as_retired_run_ids(tmp_path, monkeypatch):
    """`zombie_retired_run_ids` reads every marker in the batch body, so the batching changes where
    the record lives, never how the dedupe works."""
    body = ("<!-- zero-job-retirement-batch -->\n\n## Technical\n\n"
            "- retired: run 11 <!-- zero-job-zombie-retired: run 11 -->\n"
            "- retired: run 12 <!-- zero-job-zombie-retired: run 12 -->\n")
    _gh_stub_with_issues(tmp_path, [{"body": body}], {}, monkeypatch)
    assert czp.zombie_retired_run_ids("asimov-agent/llgenie") == {11, 12}
