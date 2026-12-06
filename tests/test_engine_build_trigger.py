"""The "will" arm of the pin-bump gate: a PR that repins an engine triggers the producer (issue #1633).

`scripts/check_engine_pins_published.py` is the merged "may" arm (#1631/#1622): a bump PR may not MERGE
until its image is published. `scripts/engine_build_trigger.py` is the "will" arm this issue adds: the PR
itself dispatches `engine-build push=true` for exactly the CELLS it repins and awaits each run's verdict,
so a bump does not sit red-and-idle until a human remembers to dispatch the producer. Cell granularity
is the dispatch unit (issue #2590): an arch-less dispatch of a `DEFAULT_CPU_ONLY` engine builds only its
cpu cell, so a repinned GPU cell (the #2582 rocm tag) was never built by the trigger.

Hermetic: the repin set is stubbed and the chef is a fake `gh` that answers run-list/dispatch-verdict from
a fixed in-memory state, so the dispatch-and-wait AND the verdict logic are driven with real JSON — no
network, no real dispatch. Mirrors the fake-digest pattern of tests/test_check_engine_pins_published.py (#169).
The module is invoked IN-PROCESS (`ebt.main(...)`) so the monkeypatches bind — calling the script as a
subprocess would run the real 13-engine repin set and touch nothing the patches cover.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

import scripts.engine_build_trigger as ebt  # noqa: E402

_BASE = "deadbeef00000000000000000000000000000000"


def _stub_base(monkeypatch) -> None:
    monkeypatch.setattr(ebt.base_ref, "resolve_base", lambda explicit="", quiet=False: _BASE)


def _stub_repin(monkeypatch, engine=None, variant="cpu") -> None:
    if engine is None:
        monkeypatch.setattr(ebt.cpp, "repinned_cells", lambda base, root=None: [])
    else:
        monkeypatch.setattr(ebt.cpp, "repinned_cells", lambda base, root=None: [(engine, variant)])
    # The published-skip probe (issue #2892) reaches the registry through `engine_image._digest_http`;
    # every dispatch-path test models an UNPUBLISHED cell (the fake-gh chef owns dispatch/await), so the
    # probe stays hermetic. Published cells are covered by their own tests below, which restub it.
    monkeypatch.setattr(ebt, "_published",
                        lambda engine, variant, digest=None, registry="": (False, f"fake/{engine}:{variant}"))


def _fake_gh(monkeypatch, before_ids=None, new_run=None, guard_conclusion="success", stall_holder=None,
             single_run_404=False, list_missing=False, dispatch_rc=0, dispatch_err="", checkout_ref="HEAD",
             per_run=None, deep_run=None, page_size=100, live_ids=None, queued_roster=None,
             cancel_err="", live_head=None, dispatch_failures=0, holder_jobs=None):
    """A fake `gh`-API recorder. `_gh` is a module-level function (not the `gh` binary), so we stub the API
    read path; the `gh workflow run` dispatch call is a subprocess we neutralize by replacing
    `subprocess.run` below, and `_sh` (the fan-out seam, issue #3066) is left real so a wave's dispatch/
    await order is observable in the recorded calls.

    `single_run_404=True` models the #2059 poll race: the SINGLE-run endpoint
    (`/actions/runs/<id>`) answers the API's real 404 body (`{"message":"Not Found","status":"404"}`)
    while the run LIST still carries the run's true verdict — so `_run_verdict`'s list fallback is what
    resolves it.

    `per_run={"77": {...}}` (issue #3066) answers the single-run endpoint PER run id, which a fan-out
    wave needs: one wave has one run per cell and their verdicts differ (a cpu cell succeeds while its
    rocm tail is still queued behind the push group).

    `deep_run={"id": "77", "page": 4, "status": "pending"}` (issue #5044) models a producer that is
    invisible on the single-run endpoint AND on every page of the engine-build run list except page
    `page`, and records every (endpoint, page) the fallback reads in `state["pages_read"]`.

    `page_size=3, live_ids=["8"]` (issue #5045) make the list PAGINATED: a `page=N` read answers with
    exactly that page's slice in the `[count, id, ...]` shape the paged jq emits, and ids in
    `live_ids` carry `status: in_progress`. That lets a test prove a dispatch or a push-group holder
    deeper than page 1 is still found, and count the pages the scan actually reads.
    """
    state = {"new_id": "77", "guard_conclusion": guard_conclusion, "dispatched": False,
             "dispatch_ids": [], "api_calls": [], "seq": [], "pages_read": [], "paged_reads": [],
             "dispatch_attempts": 0}

    def _verdict_for(run_id: str):
        """Per-run verdict (issue #3066): a fan-out wave has one run per cell and their states differ."""
        if per_run is not None:
            return per_run.get(str(run_id))
        return new_run

    def fake_gh_api(repo, *args, gh="gh", endpoint="runs", path=""):
        # args: ("?per_page=100", "--jq", "<expr>")  OR  ("<runid>/jobs", "--jq", "<expr>")  OR  ("<runid>", "--jq", ...)
        target = args[0] if args else ""
        target_jq = args[2] if len(args) > 2 else ""
        state["seq"].append(("api", target))
        if "branches/" in target:
            # issue #5060 head-freshness read: the branch ref's CURRENT sha. No `live_head` means the
            # read answers nothing — the guard must then proceed, not refuse to dispatch.
            return json.dumps({"commit": {"sha": live_head}} if live_head else {})
        in_progress_ids = ({str(stall_holder)} if stall_holder else set()) | {str(x) for x in (live_ids or [])}
        if "per_page=100" in target:
            # Issue #5053: the superseded-head sweep asks the SAME paged list for a DIFFERENT
            # shape - `select(.status == "queued")` rows carrying `head_sha`/`head_branch`. The
            # fake models that jq against `queued_roster` so the expiry runs on real JSON.
            if "head_sha" in target_jq:
                _pg = re.search(r"[?&]page=(\d+)", target)
                _page = int(_pg.group(1)) if _pg else 1
                state["paged_reads"].append((endpoint, _page))
                roster = [r for r in (queued_roster or [])
                          if r.get("status") in ebt.WAITING_STATUSES
                          and r.get("event") == "workflow_dispatch"]
                page_rows = roster[(_page - 1) * page_size: _page * page_size]
                return json.dumps([len(page_rows)] + [
                    {k: r.get(k) for k in ("id", "head_sha", "head_branch", "created_at")}
                    for r in page_rows])
            # #2059 list fallback: `_run_verdict` re-reads a 404'd run from the LIST with the jq
            # `select((.id|tostring) == "<id>") | {status, conclusion, completed_at}`. Model THAT:
            # the list carries the true verdict of the dispatched run (single_run_404 only affects
            # the single-run endpoint).
            if "select((.id|tostring)" in target_jq:
                if list_missing:
                    return ""  # the id is invisible on BOTH endpoints (a genuine unresolved 404)
                if deep_run is not None:
                    # issue #5044 shape: the producer is invisible on the single-run endpoint AND on
                    # every page of the list except `deep_run["page"]` — the repo-wide page-1 read used
                    # to miss it and call it a poll race.
                    _d_id = re.search(r'== "(\d+)"', target_jq)
                    _pg = re.search(r"[?&]page=(\d+)", target)
                    _page = int(_pg.group(1)) if _pg else 1
                    state["pages_read"].append((endpoint, _page))
                    if _d_id and _d_id.group(1) == str(deep_run["id"]) and _page == deep_run["page"]:
                        return json.dumps({"status": deep_run["status"],
                                          "conclusion": deep_run.get("conclusion")})
                    return ""
                if state["dispatch_ids"]:
                    _m_id = re.search(r'== "(\d+)"', target_jq)
                    _v = _verdict_for(_m_id.group(1)) if _m_id else new_run
                    if _v is not None:
                        return json.dumps(_v if isinstance(_v, dict) else {})
                return ""
            # The mock models the GitHub API's ACTUAL `.path` shape — no leading slash (the
            # leading-slash spelling in a source filter matches 0 runs and makes discovery
            # always "new run not found"; see openspec/changes/fix-engine-build-trigger-path-filter).
            runs = [{"id": str(_id), "event": "workflow_dispatch",
                     "path": ".github/workflows/engine-build.yml"} for _id in (before_ids or [])]
            # Apply the `.path == "…"` literal the SOURCE filter passes, exactly as the API would:
            # the mock runs carry the real no-leading-slash path, so a source filter that asks for
            # `/.github/…` matches nothing and the discovery loop correctly reports "no new run".
            m = re.search(r'\.path == "([^"]+)"', target_jq)
            if m:
                runs = [r for r in runs if r.get("path") == m.group(1)]
            # A run that is still `pending`/queued (our dispatched run, or a genuinely queued one) is
            # NOT a push-group holder: `_push_group_holder` filters `.status == "in_progress"` (the
            # global engine-build-push gate is held only by a RUN THAT IS RUNNING). The fake must
            # model that filter or it would surface a pending run as the gate holder.
            def _mark(r):
                r = dict(r)
                if r["id"] in in_progress_ids:
                    r["status"] = "in_progress"  # a holder placed deep in the list (#5045)
                else:
                    r.setdefault("status", "queued")
                return r
            runs = [_mark(r) for r in runs]
            # A stall holder is an in_progress push run that `_push_group_holder` picks up; it is
            # present in the list both before and after our dispatch (so it never counts as "new").
            if stall_holder:
                runs.insert(0, {"id": str(stall_holder), "event": "workflow_dispatch",
                                "path": ".github/workflows/engine-build.yml",
                                "status": "in_progress"})
            # The dispatched runs exist ONLY after the (neutralized) dispatch subprocess ran, so the
            # before/after diff the code computes behaves like the real API: the new ids are absent
            # before. EVERY dispatch (issue #2892's one permitted replacement included) starts its OWN
            # run — 77, then 78, … — or the replacement's discovery loop would model a dispatch that
            # GitHub actually did start as "no run appeared".
            for _did in state["dispatch_ids"]:
                runs.append({"id": _did, "event": "workflow_dispatch",
                             "path": ".github/workflows/engine-build.yml"})
            # Issue #5045: a paged read asks for `page=N`, so the fake answers with THAT page's slice
            # and the `[count, id, ...]` array the paged jq emits. jq filters run WITHIN a page, as
            # the API delivers it — a run deeper than `page_size` is invisible to a page-1 read,
            # which is exactly the production shape these tests measure.
            _pg = re.search(r"[?&]page=(\d+)", target)
            _page = int(_pg.group(1)) if _pg else 1
            # `pages_read` belongs to the #5044 verdict fallback; discovery paging is tracked
            # separately so a test can count the discovery reads on its own (#5045).
            state["paged_reads"].append((endpoint, _page))
            page_runs = runs[(_page - 1) * page_size: _page * page_size]
            # `_push_group_holder` filters `.status == "in_progress"`; the plain reads do not.
            matched = ([r for r in page_runs if r.get("status") == "in_progress"]
                       if "in_progress" in target_jq else page_runs)
            if target_jq.startswith("[.workflow_runs"):
                return json.dumps([len(page_runs)] + [r["id"] for r in matched])
            return "\n".join(str(r["id"]) for r in matched)
        if "/jobs" in target:
            # issue #6180: the engine of a dispatched run is read from its producer JOB names. A test
            # can give a stall holder real jobs so the scoping is exercised against real JSON.
            rid = target.split("/")[0]
            if holder_jobs and rid in holder_jobs:
                return json.dumps({"jobs": [{"name": name, "status": "in_progress", "conclusion": None}
                                            for name in holder_jobs[rid]]})
            return json.dumps({"jobs": [{"name": "guard", "conclusion": state["guard_conclusion"]}]})
        # single-run verdict
        if single_run_404:
            # The API's real 404 body — exactly what `gh api .../actions/runs/<id>` prints on stdout
            # (measured: `{"message":"Not Found",...,"status":"404"}`, rc=1). The old code parsed this
            # as a dict whose `status` is the literal string "404" and never concluded (issue #2059).
            return json.dumps({"message": "Not Found",
                               "documentation_url":
                                   "https://docs.github.com/rest/actions/workflow-runs#get-a-workflow-run",
                               "status": "404"})
        _one = _verdict_for(target)
        return json.dumps(_one if _one is not None else {"status": "queued", "conclusion": None})

    monkeypatch.setattr(ebt, "_gh", fake_gh_api)

    # Neutralize the actual `gh workflow run` dispatch and any `git` read: the code path under test is the
    # await/verdict logic, driven by fake_gh_api above — the real binary must never be reached. The dispatch
    # call also flips `state["dispatched"]`, making the new run's id visible to subsequent run-list reads.
    recorded = {"calls": []}

    def fake_run(*args, **kwargs):
        recorded["calls"].append(args[0] if args else None)
        arg0 = args[0] if args else []
        if len(arg0) >= 2 and arg0[:2] == ["gh", "workflow"]:
            state["dispatch_attempts"] += 1
            # `dispatch_failures=N` (issue #6155) scripts the FIRST N dispatch attempts as a refusal:
            # a refused dispatch starts no run, so the run only appears on the attempt that succeeds.
            if dispatch_rc or state["dispatch_attempts"] <= dispatch_failures:
                return type("R", (), {"stdout": "", "stderr": dispatch_err,
                                      "returncode": dispatch_rc or 1})()
            state["dispatched"] = True
            state["dispatch_ids"].append(state["new_id"])
            # The ORDER of the (engine, arch) fields is what the fan-out ordering rule is about
            # (issue #3066), and its position in `state["seq"]` proves every cell of a wave was
            # queued before the first read of a producer verdict.
            state["seq"].append(("dispatch", [a for a in arg0 if "=" in a or a == "engine-build"]))
            state["new_id"] = str(int(state["new_id"]) + 1)
            return type("R", (), {"stdout": "", "stderr": "", "returncode": 0})()
        if len(arg0) >= 3 and arg0[:3] == ["gh", "run", "cancel"]:
            # Issue #5053: the superseded-head sweep cancels through THIS seam, so a test can prove
            # the expiry ran BEFORE the wave joined the queue and that the live head was untouched.
            state["seq"].append(("cancel", str(arg0[3])))
            if cancel_err:
                return type("R", (), {"stdout": "", "stderr": cancel_err, "returncode": 1})()
            return type("R", (), {"stdout": f"Cancelling run {arg0[3]}...", "stderr": "",
                                  "returncode": 0})()
        if len(arg0) >= 3 and arg0[:3] == ["git", "rev-parse", "--abbrev-ref"]:
            # A `pull_request` checkout is detached: the real command prints the literal `HEAD`.
            return type("R", (), {"stdout": checkout_ref + "\n", "stderr": "", "returncode": 0})()
        return type("R", (), {"stdout": "", "stderr": "", "returncode": 0})()

    monkeypatch.setattr(ebt.subprocess, "run", fake_run)
    state["dispatch_argv"] = recorded
    return state


def _run(argv):
    return ebt.main(argv)


def test_no_engine_repinned_is_green_and_hermetic(monkeypatch):
    """A PR that repins nothing dispatches nothing: green, zero dispatch (~the may arm's hermetic rule)."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine=None)
    _fake_gh(monkeypatch, before_ids=[1], new_run=None)
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main", "--gh", "gh"])
    assert rc == 0


def test_a_repin_dispatches_push_true_and_awaits_the_verdict(monkeypatch):
    """A PR that repins one engine dispatches engine-build push=true for it and passes on run success."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    _fake_gh(monkeypatch, before_ids=[1],
             new_run={"status": "completed", "conclusion": "success", "completed_at": "2026-11-03T00:00:00Z"})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main", "--gh", "gh"])
    assert rc == 0


def test_a_failed_producer_run_reds_the_trigger(monkeypatch):
    """A dispatched run that completes non-success makes the trigger exit non-zero (the verdict is the fact)."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    _fake_gh(monkeypatch, before_ids=[1],
             new_run={"status": "completed", "conclusion": "failure", "completed_at": "2026-11-03T00:00:00Z"})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main", "--gh", "gh"])
    assert rc == 1


def test_guard_refused_is_named_not_a_bare_failure(monkeypatch):
    """A producer run refused at ITS OWN trigger guard is reported `NOT VERIFIED`, never a bare failure."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    _fake_gh(monkeypatch, before_ids=[1],
             new_run={"status": "completed", "conclusion": "failure", "completed_at": "2026-11-03T00:00:00Z"},
             guard_conclusion="failure")
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main", "--gh", "gh"])
    assert rc == 1


def test_success_producer_terminates_even_with_status_not_completed(monkeypatch, capsys):
    """A producer that concludes `success` is TERMINAL even when its `status` stays in_progress.

    Regression for the hung trigger (issue #1994): the trigger's await loop used to conclude ONLY on
    `status == \"completed\"`, so a SUCCESS producer whose run object reads to the poll as a stale/
    mid-flight snapshot (e.g. `{status: in_progress, conclusion: success}`) held the trigger in_progress
    until its wall-clock bound (measured: trigger run 42352054921 hung 3h54m on producer 42352074711
    which was `{status: completed, conclusion: success, completed_at: null}`). #1936 made `cancelled`/
    `skipped` terminal; `success` is the green mirror. A far `--wait-min` proves we do not wait it out.
    """
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    _fake_gh(monkeypatch, before_ids=[1],
             new_run={"status": "in_progress", "conclusion": "success"})
    # `--wait-min 0` becomes the wall-clock bound of the test: on the OLD code (no success branch)
    # the loop falls through to the deadline and expires — rc 1 — so a regression fails FAST instead
    # of polling out a long bound; the success branch returns before the deadline, rc 0.
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main",
               "--wait-min", "0", "--gh", "gh"])
    assert rc == 0
    captured = capsys.readouterr()
    assert "producer run 77 success" in captured.out


def test_cancelled_producer_terminates_with_named_cause(monkeypatch, capsys):
    """A producer that concludes `cancelled` is TERMINAL: the trigger stops waiting and names the cause
    instead of polling a run whose `status` never flips to `completed`.

    Regression for the hung trigger (issue #1931): run 42326516316 sat `in_progress` 3.5h on producer
    run 42326545643 which was CANCELLED 12 s after the trigger started. GitHub may report a
    concurrency-cancelled run with `conclusion: cancelled` while its `status` stays `in_progress`, so
    the terminal decision must come from the CONCLUSION. A far `--wait-min` proves we do not wait it out.
    """
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    _fake_gh(monkeypatch, before_ids=[1],
             new_run={"status": "in_progress", "conclusion": "cancelled"})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main",
               "--wait-min", "120", "--gh", "gh"])
    assert rc == 1
    captured = capsys.readouterr()
    assert "producer cancelled — nothing to wait for" in captured.err


def test_skipped_producer_terminates_with_named_cause(monkeypatch, capsys):
    """A producer that concludes `skipped` is equally terminal — nothing to wait for (#1931)."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    _fake_gh(monkeypatch, before_ids=[1],
             new_run={"status": "in_progress", "conclusion": "skipped"})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main",
               "--wait-min", "120", "--gh", "gh"])
    assert rc == 1
    captured = capsys.readouterr()
    assert "producer skipped — nothing to wait for" in captured.err


def test_a_404_poll_that_is_visible_in_the_run_list_concludes_success(monkeypatch, capsys):
    """A producer that SUCCEEDED while its single-run endpoint kept answering 404 must conclude SUCCESS.

    Regression for the #2059 hung trigger: the old poll parsed the API's 404 body
    (`{"message":"Not Found","status":"404"}`) as a run whose `status` is the literal string "404",
    which matches NO terminal branch, so it polled the full 60-min bound and then reported
    `never concluded, last status 404` on a producer that had already succeeded (measured: #1982
    producer 42428385314 `success`). `_run_verdict` re-reads the id from the run LIST, which carries
    the same fields. A far `--wait-min` proves we do not wait the bound out.
    """
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="surogate")
    # The run is INVISIBLE on /actions/runs/<id> but SUCCEEDED in the run list.
    _fake_gh(monkeypatch, before_ids=[1],
             new_run={"status": "completed", "conclusion": "success"},
             single_run_404=True)
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main",
               "--wait-min", "120", "--gh", "gh"])
    assert rc == 0, "a 404-visible-but-successful producer must not red the trigger"
    captured = capsys.readouterr()
    assert "producer run 77 success" in captured.out
    # The re-resolution is a RECORDED decision (#1796), not a silent skip: a reader must be able to
    # see that the single-run endpoint 404'd and the run list supplied the verdict.
    assert "404 on the single-run endpoint" in captured.out, captured.out


def test_an_unresolved_404_at_expiry_is_named_a_poll_race_not_a_build_failure(monkeypatch, capsys):
    """When the id resolves on NEITHER endpoint for the whole bound, the failure must SAY so.

    A reader has to be able to tell a poll-visibility race from a producer that genuinely concluded
    and failed — issue #2059's third acceptance criterion.
    """
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="surogate")
    _fake_gh(monkeypatch, before_ids=[1],
             new_run={"status": "completed", "conclusion": "success"},
             single_run_404=True, list_missing=True)
    # --wait-min 0 expires on the first poll, so the test drives the bound instantly.
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main",
               "--wait-min", "0", "--gh", "gh"])
    assert rc == 1
    err = capsys.readouterr().err
    assert "POLL-VISIBILITY race" in err, err
    assert "not a build result" in err, err


def test_a_producer_visible_only_on_a_later_page_resolves(monkeypatch, capsys):
    """A producer queued hours behind the push group is resolved, not reported as a phantom 404.

    Regression for issue #5044 (measured PR #5013 trigger run 46969560803, producer 46970136453):
    the single-run endpoint 404s and the run is NOT on the first page of the repo-wide list, so the
    old one-page fallback answered nothing and every cell of the wave expired as
    `producer run <id> never concluded, last status 404`. The fallback now pages the engine-build
    workflow's own run list, so a hit on page 4 still yields the verdict.
    """
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="surogate")
    state = _fake_gh(monkeypatch, before_ids=[1], new_run=None, single_run_404=True,
                     deep_run={"id": "77", "page": 4, "status": "completed", "conclusion": "success"})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main",
               "--wait-min", "120", "--gh", "gh"])
    assert rc == 0, "a producer found on page 4 of the list must not expire as a 404"
    captured = capsys.readouterr()
    assert "producer run 77 success" in captured.out, captured.out
    assert "resolved from page 4 of the engine-build.yml run list" in captured.out, captured.out
    # The scan is scoped to the engine-build workflow, not the repo-wide list of every workflow.
    assert all(ep == "workflows/engine-build.yml/runs" for ep, _page in state["pages_read"]), state["pages_read"]


def test_the_fallback_pages_the_workflow_list_within_the_bound(monkeypatch, capsys):
    """The deep read is bounded: at most `LIST_FALLBACK_PAGES` pages, all on the workflow's own list."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="surogate")
    state = _fake_gh(monkeypatch, before_ids=[1], new_run=None, single_run_404=True,
                     deep_run={"id": "77", "page": 99, "status": "completed", "conclusion": "success"})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main",
               "--wait-min", "0", "--gh", "gh"])
    assert rc == 1
    pages = [page for _ep, page in state["pages_read"]]
    assert pages == list(range(1, ebt.LIST_FALLBACK_PAGES + 1)), pages
    err = capsys.readouterr().err
    assert "POLL-VISIBILITY race" in err, err


def test_a_producer_no_page_carries_keeps_the_404_verdict(monkeypatch, capsys):
    """A run absent from every page still expires as the recorded 404 poll race (#2059, #5044)."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="surogate")
    _fake_gh(monkeypatch, before_ids=[1], new_run=None, single_run_404=True,
             deep_run={"id": "77", "page": 99, "status": "completed", "conclusion": "success"})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main",
               "--wait-min", "0", "--gh", "gh"])
    assert rc == 1
    err = capsys.readouterr().err
    assert "last status 404" in err, err
    assert "not a build result" in err, err


def test_dispatch_discovery_reads_a_run_queued_past_the_first_page(monkeypatch):
    """Regression for issue #5045: `_existing_run_ids` read ONE page of the repo-wide run list, so a
    engine-build dispatch sitting deeper than 100 runs was invisible — and the before/after diff
    (#2059) that names the producer run then mislabels whatever page 1 does carry. Discovery now pages
    the engine-build workflow's own list, bounded by `LIST_FALLBACK_PAGES`."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="surogate")
    state = _fake_gh(monkeypatch, before_ids=list(range(1, 10)), page_size=3)
    ids = ebt._existing_run_ids("asimov-agent/llgenie", "gh")
    assert ids == {str(i) for i in range(1, 10)}, ids
    pages = [p for _endpoint, p in state["paged_reads"]]
    assert pages == [1, 2, 3, 4], pages  # page 4 carries 0 runs, so the scan stops there


def test_the_push_group_holder_is_found_deep_in_the_workflow_list(monkeypatch):
    """A push run holding the global `engine-build-push` group, three pages deep, is still named as
    the stall holder (issue #5045): the run sits on page 3 of a 3-per-page list, so a page-1 read
    would report the gate free and an expired cell would blame no holder."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="surogate")
    state = _fake_gh(monkeypatch, before_ids=list(range(1, 10)), page_size=3, live_ids=["8"])
    holder = ebt._push_group_holder("asimov-agent/llgenie", "gh", "surogate")
    assert holder == "8", holder
    pages = [p for _endpoint, p in state["paged_reads"]]
    assert pages == [1, 2, 3, 4], pages  # the holder is on page 3; page 4 ends the scan


def test_discovery_paging_stops_at_the_first_empty_page(monkeypatch):
    """The scan is self-terminating, not bounded-by-assumption (issue #5045): a list that ends on
    page 1 costs exactly two calls — page 2 is where the emptiness is discovered."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="surogate")
    state = _fake_gh(monkeypatch, before_ids=[1, 2, 3], page_size=3)
    ids = ebt._existing_run_ids("asimov-agent/llgenie", "gh")
    assert ids == {"1", "2", "3"}, ids
    pages = [p for _endpoint, p in state["paged_reads"]]
    assert pages == [1, 2], pages
    assert len(pages) <= ebt.LIST_FALLBACK_PAGES


def test_wait_expiry_names_the_run_and_last_status(monkeypatch, capsys):
    """A producer that NEVER concludes cannot hold the trigger past `wait_min`: expiry fails with the
    run id and its last known status, never a bare `concluded queued/None` (#1931, wall-clock bound).
    `--wait-min 0` expires on the first poll so the test drives the bound instantly."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    _fake_gh(monkeypatch, before_ids=[1],
             new_run={"status": "in_progress", "conclusion": None})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main",
               "--wait-min", "0", "--gh", "gh"])
    assert rc == 1
    captured = capsys.readouterr()
    assert "wait bound (0 min) expired" in captured.err
    assert "producer run 77 never concluded" in captured.err
    assert "last status in_progress" in captured.err


def test_stalled_behind_push_holder_is_named_not_a_bare_queued(monkeypatch, capsys):
    """A dispatched run left `pending` behind the global engine-build-push group must be reported as
    STALLED with its holder named — never a bare `concluded queued/None` that invites a futile re-dispatch.

    Regression for the #1696 diagnosis (issue #1860): channel 42201352115 sat pending/0-jobs for 3h+,
    gated behind holder 42191808660's hung vllm-rocm; `engine_build_trigger.py` then bailed at deadline
    with only `concluded queued/None`, so the reviewer saw nothing to identify the concurrency gate.
    """
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="vllm")
    # Holder "5" (in_progress push run) gates the new run "77", which stays `pending` (0-jobs).
    _fake_gh(monkeypatch, before_ids=[99], new_run={"status": "pending", "conclusion": None},
             stall_holder="5")
    # --wait-min 0 makes the deadline expire on the first poll, so the test runs instantly and still
    # exercises the stall branch (status "pending" != completed).
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main",
               "--wait-min", "0", "--gh", "gh"])
    assert rc == 1
    captured = capsys.readouterr()
    assert "STALLED behind engine-build-push group holder run 5" in captured.err
    assert "re-dispatch queues behind the same gate" in captured.err
    # The wait bound expired while the run sat pending; the line names the run, its last status and
    # the holder — never a bare `concluded pending/None` (the message shape #1931 makes explicit).
    assert "wait bound (0 min) expired" in captured.err
    assert "last status pending" in captured.err


def test_stalled_without_holder_is_a_plain_failure(monkeypatch, capsys):
    """A pending run with NO holder found is still a failure, but without the STALLED suffix."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="vllm")
    _fake_gh(monkeypatch, before_ids=[99], new_run={"status": "pending", "conclusion": None},
             stall_holder=None)
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main",
               "--wait-min", "0", "--gh", "gh"])
    assert rc == 1
    captured = capsys.readouterr()
    assert "STALLED behind" not in captured.err
    # A pending run with no holder still fails at the wait bound, named with run + last status.
    assert "wait bound (0 min) expired" in captured.err
    assert "last status pending" in captured.err


def test_report_never_dispatches(monkeypatch):
    """`report` names the repinned set but never dispatches (returns before any dispatch path)."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    _fake_gh(monkeypatch, before_ids=[1], new_run=None)
    rc = _run(["report", "--base", _BASE])
    assert rc == 0


def test_a_stalled_gh_call_cannot_hold_the_poll_past_its_deadline(monkeypatch):
    """The poll bound is authoritative even when a single `gh`/shell call blocks.

    Regression for the hung trigger (run 42180155072): `_sh` used `subprocess.run` with NO
    timeout, so a stalled `gh api` never returned and the `time.time() > deadline` check in
    `_dispatch_and_wait` was never reached. `_sh` must now cap each subprocess at
    SUBPROCESS_TIMEOUT and yield "" on TimeoutExpired, so the deadline decides.
    """
    monkeypatch.setattr(ebt, "SUBPROCESS_TIMEOUT", 1)  # 1s cap so a slow call fails fast
    t0 = time.time()
    out = ebt._sh([sys.executable, "-c", "import time; time.sleep(10)"])
    # The stalled subprocess is bounded: _sh returns promptly, "" on TimeoutExpired.
    assert out == ""
    assert time.time() - t0 < 5  # returned in ~1s, not after the 10s sleep


def test_dry_run_prints_the_plan_without_dispatching(monkeypatch, capsys):
    """`--dry` prints the dispatch plan and dispatches nothing."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    _fake_gh(monkeypatch, before_ids=[1], new_run=None)
    rc = _run(["check", "--base", _BASE, "--dry", "--repo", "asimov-agent/llgenie",
               "--branch", "main", "--gh", "gh"])
    assert rc == 0
    captured = capsys.readouterr()
    assert "would dispatch engine-build push=true moving_tags=false engine=llama.cpp arch=cpu" in captured.out


def test_a_repinned_gpu_cell_is_dispatched_with_its_explicit_arch(monkeypatch, capsys):
    """#2590: a change repinning ONLY the rocm cell of a DEFAULT_CPU_ONLY engine gets THAT cell dispatched.

    `vllm` builds cpu only when the producer is dispatched with no arch (issue #1836 narrowing).
    On PR #2582 the repin was the rocm cell: the trigger dispatched a bare `engine=vllm`, run
    43248400389 built only the cpu cell, and the new rocm tag stayed unpublished — the may arm
    (which expands a repinned ENGINE to every committed cell, rocm included) stayed red until a
    human dispatched `arch=rocm` out-of-band (run 43264436280). The will arm now dispatches per
    cell, so the cell the may arm demands is the cell the trigger actually produces.
    """
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="vllm", variant="rocm")
    state = _fake_gh(monkeypatch, before_ids=[1],
                     new_run={"status": "completed", "conclusion": "success",
                              "completed_at": "2026-11-12T00:00:00Z"})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie",
               "--branch", "feat/rocm", "--gh", "gh"])
    assert rc == 0
    argv = _dispatch_argvs(state)[0]
    fields = [argv[i + 1] for i in range(len(argv) - 1) if argv[i] == "--field"]
    assert fields == ["engine=vllm", "push=true", "moving_tags=false", "arch=rocm"]
    out = capsys.readouterr().out
    assert "1 repinned cell(s) vs" in out
    assert "OK engine=vllm arch=rocm" in out


def test_the_dry_plan_names_the_cell_arch_and_never_an_archless_dispatch(monkeypatch, capsys):
    """The dry plan IS the dispatch plan: `engine=<id> arch=<variant>` per cell, never arch-less."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="vllm", variant="rocm")
    _fake_gh(monkeypatch, before_ids=[1], new_run=None)
    rc = _run(["check", "--base", _BASE, "--dry", "--repo", "asimov-agent/llgenie",
               "--branch", "main", "--gh", "gh"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "would dispatch engine-build push=true moving_tags=false engine=vllm arch=rocm @ main" in out
    assert "engine=vllm @ main" not in out


# ---------------------------------------------------------------------------
# dispatch-at-the-branch (issue #2089) — a `pull_request` checkout is DETACHED
# ---------------------------------------------------------------------------
def _dispatch_argvs(state: dict) -> list[list[str]]:
    return [c for c in state["dispatch_argv"]["calls"] if c and c[:2] == ["gh", "workflow"]]


def test_a_detached_pull_request_checkout_dispatches_at_the_head_ref(monkeypatch, capsys):
    """A detached checkout dispatches at GITHUB_HEAD_REF, NEVER at the literal `HEAD` (issue #2089).

    `git rev-parse --abbrev-ref HEAD` prints `HEAD` on a `pull_request` checkout, and
    `gh workflow run --ref HEAD` is rejected with HTTP 422 `No ref found for: HEAD`, so the repin
    PR never actually built (PR #1696). No `--branch` is passed here: the ref must come from the
    variable Actions exports, and the dispatched run id must still be awaited and recorded.
    """
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    monkeypatch.setenv("GITHUB_HEAD_REF", "feat/bump-llamacpp")
    state = _fake_gh(monkeypatch, before_ids=[1],
                     new_run={"status": "completed", "conclusion": "success",
                              "completed_at": "2026-11-08T00:00:00Z"})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--gh", "gh"])
    assert rc == 0
    argvs = _dispatch_argvs(state)
    assert argvs, "nothing was dispatched at all"
    argv = argvs[0]
    assert argv[argv.index("--ref") + 1] == "feat/bump-llamacpp"
    assert "HEAD" not in argv
    # The dispatched run's own id is the verdict — recorded, not inferred from the exit code.
    assert "producer run 77 success" in capsys.readouterr().out


def test_a_detached_checkout_that_names_no_ref_refuses_instead_of_dispatching(monkeypatch, capsys):
    """With no branch anywhere, the trigger REFUSES and names the fix — it never dispatches at HEAD."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    monkeypatch.delenv("GITHUB_HEAD_REF", raising=False)
    state = _fake_gh(monkeypatch, before_ids=[1], new_run=None, checkout_ref="HEAD")
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--gh", "gh"])
    assert rc == 1
    assert _dispatch_argvs(state) == [], "a reference-less checkout must not dispatch at all"
    err = capsys.readouterr().err
    assert "refusing to dispatch" in err
    assert "GITHUB_HEAD_REF" in err


def test_every_dispatch_input_gets_its_own_field_argument(monkeypatch):
    """`gh workflow run --field` takes ONE value: each input is its own `--field` (issue #2089).

    On `main` the argv was `["--field", "engine=x", "push=true"]`, which hands `push=true` to `gh`
    as a POSITIONAL argument — the CLI rejects the call and no run starts. Measured as a
    pull_request trigger run that dispatched nothing and printed a bare `run  concluded queued/None`
    (run 42423190271 job 128555865778).
    """
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp", variant="rocm")
    state = _fake_gh(monkeypatch, before_ids=[1], new_run={"status": "completed", "conclusion": "success"})
    assert _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie",
                 "--branch", "feat/bump", "--arch", "rocm", "--gh", "gh"]) == 0
    argv = _dispatch_argvs(state)[0]
    # every input pair is `--field <k=v>`; nothing dangles as a positional after the workflow name
    assert [argv[i] for i in range(len(argv) - 1) if argv[i] == "--field"] != []
    fields = [argv[i + 1] for i in range(len(argv) - 1) if argv[i] == "--field"]
    assert fields == ["engine=llama.cpp", "push=true", "moving_tags=false", "arch=rocm"]
    assert sum(1 for tok in argv if tok.startswith(("engine=", "push=", "arch=", "moving_tags="))) == 4


def test_a_rejected_dispatch_reports_the_cli_reason_not_a_bare_failure(monkeypatch, capsys):
    """A dispatch the CLI refuses prints its own error text (HTTP 422 …), never an empty run id."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    state = _fake_gh(monkeypatch, before_ids=[1], new_run=None,
                     dispatch_rc=1,
                     dispatch_err="gh: HTTP 422 (Unprocessable Entity) — the workflow input 'arch' is not valid")
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie",
               "--branch", "feat/bump", "--gh", "gh"])
    assert rc == 1
    assert _dispatch_argvs(state), "the rejected dispatch was still attempted"
    err = capsys.readouterr().err
    assert "HTTP 422" in err
    assert "the workflow input 'arch' is not valid" in err


def test_a_rate_limited_dispatch_is_retried_until_the_run_appears(monkeypatch, capsys):
    """A dispatch the Actions token throttles is dispatched again, and the cell is not lost (issue #6155).

    Measured on PR #6152: trigger run 47561321590 refused every cell of the wave with `HTTP 403: API
    rate limit exceeded for installation` in the same second and reported each as a MISSING VARIANT —
    a throttle read as a build gap. The chef here refuses once, then answers success.
    """
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    monkeypatch.setattr(ebt, "DISPATCH_RETRY_DELAY", 0)  # no real sleeping in the hermetic suite
    state = _fake_gh(monkeypatch, before_ids=[1],
                     new_run={"status": "completed", "conclusion": "success"},
                     dispatch_failures=1,
                     dispatch_err="gh: HTTP 403 (Forbidden) — API rate limit exceeded for installation")
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie",
               "--branch", "feat/bump", "--gh", "gh"])
    assert rc == 0
    assert state["dispatch_attempts"] == 2, "the throttled dispatch was retried exactly once"
    err = capsys.readouterr().err
    assert "[retry]" in err and "rate limit" in err


def test_a_non_rate_limit_refusal_is_not_retried(monkeypatch):
    """A real rejection (bad ref, unknown input, no permission) is reported once, never retried."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    monkeypatch.setattr(ebt, "DISPATCH_RETRY_DELAY", 0)
    state = _fake_gh(monkeypatch, before_ids=[1], new_run=None, dispatch_rc=1,
                     dispatch_err="gh: HTTP 422 (Unprocessable Entity) — the workflow input 'arch' is not valid")
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie",
               "--branch", "feat/bump", "--gh", "gh"])
    assert rc == 1
    assert state["dispatch_attempts"] == 1, "a genuine refusal must not burn the job window"


def test_the_retry_bound_is_finite_and_named_in_the_failure_line(monkeypatch, capsys):
    """Every attempt refused: the leg stops at the bound and says how many attempts it spent."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    monkeypatch.setattr(ebt, "DISPATCH_RETRY_DELAY", 0)
    state = _fake_gh(monkeypatch, before_ids=[1], new_run=None,
                     dispatch_failures=ebt.DISPATCH_RETRY_LIMIT + 5,
                     dispatch_err="gh: HTTP 403 (Forbidden) — API rate limit exceeded for installation")
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie",
               "--branch", "feat/bump", "--gh", "gh"])
    assert rc == 1
    assert state["dispatch_attempts"] == ebt.DISPATCH_RETRY_LIMIT
    err = capsys.readouterr().err
    assert f"after {ebt.DISPATCH_RETRY_LIMIT} dispatch attempt(s)" in err


# ---------------------------------------------------------------------------
# published-skip, per-arch wait budget, replacement cap (issue #2892)
# ---------------------------------------------------------------------------


def test_a_published_cell_is_skipped_and_never_dispatched(monkeypatch, capsys):
    """A repinned cell whose exact tag already resolves a manifest dispatches NOTHING and is green.

    #2892's core: reopen/re-trigger cycles re-dispatched cells that were ALREADY in GHCR (28 producer
    dispatches for ~15 distinct cells on 2026-11-17), re-queuing them at the back of the
    engine-build-push FIFO to re-publish identical layers. The probe runs first; a published cell never
    reaches the dispatch path.
    """
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    monkeypatch.setattr(ebt, "_published",
                        lambda engine, variant, digest=None, registry="":
                        (True, "llgenie-llama.cpp-cpu:deadbeef-cafe"))
    state = _fake_gh(monkeypatch, before_ids=[1], new_run=None)
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main", "--gh", "gh"])
    assert rc == 0
    assert _dispatch_argvs(state) == [], "a published cell must never be dispatched"
    out = capsys.readouterr().out
    assert "published-skip" in out
    assert "llgenie-llama.cpp-cpu:deadbeef-cafe" in out
    assert "already published at its exact tag; nothing dispatched" in out


def test_the_published_probe_resolves_the_exact_tag_via_the_may_arm_authority(monkeypatch):
    """`_published` composes the may-arm's own authority: exact tag -> registry manifest digest (#2892).

    Direct probe test (no dispatch chef): a fake `_digest_http` (the pattern of
    tests/test_check_engine_pins_published.py, #169) proves the ref probed is `REGISTRY/<exact tag>`
    and that a digest means published while an empty digest means not.
    """
    monkeypatch.setattr(ebt.cpp, "exact_tags", lambda engine, variant: f"fake-{engine}-{variant}-tag")
    seen = {}

    def fake_digest(ref):
        seen["ref"] = ref
        return ("sha256:abcd", "")

    monkeypatch.setattr(ebt.ei, "_digest_http", fake_digest)
    published, tag = ebt._published("llama.cpp", "cpu", registry="ghcr.io/asimov-agent")
    assert published is True
    assert tag == "fake-llama.cpp-cpu-tag"
    assert seen["ref"] == "ghcr.io/asimov-agent/fake-llama.cpp-cpu-tag"
    monkeypatch.setattr(ebt.ei, "_digest_http", lambda ref: ("", "manifest 404"))
    published, _ = ebt._published("llama.cpp", "cpu", registry="ghcr.io/asimov-agent")
    assert published is False


def test_the_published_probe_retries_a_blip_and_reads_exhaustion_as_inconclusive(monkeypatch):
    """Issue #5015: `_published` is tri-state and probes through `engine_image.probe_digest`.

    A transport failure is retried before any verdict; a registry that answered 404 is absence;
    attempts all dead on transport is inconclusive — never a reason to re-queue a cell.
    `ENGINE_PROBE_BACKOFF=0` keeps the retry loop hermetic (no real sleeping).
    """
    monkeypatch.setenv("ENGINE_PROBE_BACKOFF", "0")
    monkeypatch.setattr(ebt.cpp, "exact_tags", lambda engine, variant: f"fake-{engine}-{variant}-tag")

    blips = {"n": 0}

    def flaky(ref: str) -> tuple[str, str]:
        blips["n"] += 1
        if blips["n"] <= 2:
            return "", "registry unreachable: ConnectionResetError connection reset"
        return "sha256:abcd", ""

    monkeypatch.setattr(ebt.ei, "_digest_http", flaky)
    answer, tag = ebt._published("llama.cpp", "cpu", registry="ghcr.io/asimov-agent")
    assert answer is True, "a blip followed by an answer is a published cell, not a missing one"
    assert blips["n"] == 3, f"the probe answered on the third attempt, made {blips['n']}"

    monkeypatch.setattr(ebt.ei, "_digest_http", lambda ref: ("", "manifest unknown (registry answered 404)"))
    assert ebt._published("llama.cpp", "cpu", registry="ghcr.io/asimov-agent")[0] is False, \
        "a registry that answered 404 is a genuine absence — the #2892 dispatch still happens"

    monkeypatch.setattr(ebt.ei, "_digest_http",
                        lambda ref: ("", "registry unreachable: timed out"))
    assert ebt._published("llama.cpp", "cpu", registry="ghcr.io/asimov-agent")[0] is None, \
        "every attempt died on transport: the probe cannot prove absence"


def test_an_inconclusive_published_probe_dispatches_nothing(monkeypatch, capsys):
    """#5015's dispatch rule: an unanswered probe never re-queues a producer cell."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    monkeypatch.setattr(ebt, "_published",
                        lambda engine, variant, digest=None, registry="":
                        (None, "llgenie-llama.cpp-cpu:deadbeef-cafe"))
    state = _fake_gh(monkeypatch, before_ids=[1], new_run=None)
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main", "--gh", "gh"])
    assert rc == 0
    assert _dispatch_argvs(state) == [], "an unanswered probe must not dispatch a producer run"
    out = capsys.readouterr().out
    assert "inconclusive" in out and "unreachable" in out
    assert "[will] published-skip engine=" not in out, "an unanswered probe is not a skip either"
    assert "nothing dispatched: 0 published, 1 inconclusive probes" in out


def test_an_unpublished_cell_still_dispatches_and_awaits(monkeypatch, capsys):
    """No manifest at the exact tag => the old behaviour: one dispatch, awaited verdict, green on success."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    state = _fake_gh(monkeypatch, before_ids=[1],
                     new_run={"status": "completed", "conclusion": "success",
                              "completed_at": "2026-11-17T00:00:00Z"})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main", "--gh", "gh"])
    assert rc == 0
    assert len(_dispatch_argvs(state)) == 1
    out = capsys.readouterr().out
    assert "published-skip" not in out
    assert "producer run 77 success" in out


def _stub_wave(monkeypatch, outcome_for, run_id="77"):
    """Repoint the two fan-out seams (issue #3066): `_dispatch_cell` names the run a dispatch started,
    `_await_cells` records every cell it was handed (engine, arch, awaited bound) and answers verdicts.
    `outcome_for((engine, arch), wave_index)` scripts the first wave against the replacement wave."""
    seen: list[tuple[str, str, float]] = []
    waves: list[list[tuple[str, str]]] = []
    dispatches: list[tuple[str, str]] = []

    def fake_dispatch(repo, branch, engine, arch, gh):
        dispatches.append((engine, arch))
        return {"run_id": run_id}

    def fake_await(repo, pending, gh):
        wave = [p["key"] for p in pending]
        for p in pending:
            seen.append((p["key"][0], p["key"][1], p["bound_min"]))
        waves.append(wave)
        return {p["key"]: outcome_for(p["key"], len(waves) - 1) for p in pending}

    monkeypatch.setattr(ebt, "_dispatch_cell", fake_dispatch)
    monkeypatch.setattr(ebt, "_await_cells", fake_await)
    return {"seen": seen, "waves": waves, "dispatches": dispatches}


def test_rocm_cell_gets_the_extended_budget_and_cpu_keeps_the_default(monkeypatch):
    """Per-arch bounds (#2892) survive the fan-out: cpu keeps 60 as its CLASS budget — the measured cold
    rocm build (61+ min unqueued, run 44143247189) does not fit 60 — and every cell of a multi-cell wave
    is awaited at least on its own class budget, with the short class queued first (#3066)."""
    _stub_base(monkeypatch)
    monkeypatch.setattr(ebt.cpp, "repinned_cells",
                        lambda base, root=None: [("llama.cpp", "rocm"), ("llama.cpp", "cpu")])
    monkeypatch.setattr(ebt, "_published",
                        lambda engine, variant, digest=None, registry="": (False, "fake"))
    _fake_gh(monkeypatch, before_ids=[1], new_run=None)
    assert ebt._wait_budget("cpu", None) == ebt.DEFAULT_MAX_WAIT
    assert ebt._wait_budget("rocm", None) == ebt.WAIT_MIN_BY_ARCH["rocm"]
    assert ebt.WAIT_MIN_BY_ARCH["rocm"] > ebt.DEFAULT_MAX_WAIT

    w = _stub_wave(monkeypatch, lambda key, wave: {"run_id": "77", "status": "completed",
                                                   "conclusion": "success"})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main", "--gh", "gh"])
    assert rc == 0
    assert w["dispatches"] == [("llama.cpp", "cpu"), ("llama.cpp", "rocm")]
    assert w["waves"] == [[("llama.cpp", "cpu"), ("llama.cpp", "rocm")]]
    for _engine, arch, bound in w["seen"]:
        assert bound >= ebt._wait_budget(arch, None)
    assert {b for _, _, b in w["seen"]} == {ebt.DEFAULT_MAX_WAIT + ebt.WAIT_MIN_BY_ARCH["rocm"]}


def test_a_cell_is_bound_by_its_own_engine_chain_and_the_ceiling_sits_below_the_job_window():
    """A wave bound is `min(FANOUT_MAX_MINUTES, max(cell budget, the chain of its OWN engine))`: a lone
    cell keeps its class budget, a cell queues behind the publishes of its engine and of nothing else
    (issues #3066, #6179), the ceiling stays under the trigger job's 360-minute window so the script
    names the stalls instead of being killed mid-await, and an explicit `--wait-min` is never widened."""
    assert ebt._fanout_bound(150, 150, None) == 150
    assert ebt._fanout_bound(60, 60, None) == 60
    chain = 60 + 60 + 150 + 60  # llama.cpp publishes cpu, cuda, rocm, vulkan one at a time
    assert [ebt._fanout_bound(b, chain, None) for b in (60, 60, 150, 60)] == [chain] * 4
    assert chain < ebt.FANOUT_MAX_MINUTES
    assert [ebt._fanout_bound(b, 900, None) for b in (60, 150)] == [ebt.FANOUT_MAX_MINUTES] * 2
    assert ebt._fanout_bound(90, chain, 90) == 90
    assert ebt.FANOUT_MAX_MINUTES < 360


def test_the_queue_a_cell_waits_on_is_its_engine_chain_not_the_whole_wave():
    """The measured fleet wave (issue #6178) is 27 cells across 14 engines. A cell's real wait is the
    chain of publishes its engine has queued, so llama.cpp's vulkan variant waits 330 minutes and a
    lone sglang/cuda waits its own 60 — the whole-wave sum counted every engine against every cell."""
    cells = [("llama.cpp", "cpu"), ("llama.cpp", "cuda"), ("llama.cpp", "rocm"), ("llama.cpp", "vulkan"),
             ("sglang", "cuda"), ("vllm", "rocm"), ("ollama", "cpu")]
    chains = ebt._engine_chains(cells, None)
    assert chains[("llama.cpp", "vulkan")] == 330
    assert chains[("sglang", "cuda")] == 60
    assert chains[("vllm", "rocm")] == 150
    assert chains[("ollama", "cpu")] == 60
    assert ebt._fanout_bound(60, chains[("llama.cpp", "vulkan")], None) == 330
    assert ebt._fanout_bound(60, chains[("sglang", "cuda")], None) == 60


def test_a_two_engine_wave_bounds_each_cell_by_its_own_chain(monkeypatch, capsys):
    """Cells of different engines in one wave are awaited on different bounds (#6178): llama.cpp's two
    variants queue 210 minutes behind each other while sglang's single cell keeps its 60-minute class
    budget, and the fan-out line names the longest engine chain rather than a flat wave sum."""
    _stub_base(monkeypatch)
    monkeypatch.setattr(ebt.cpp, "repinned_cells",
                        lambda base, root=None: [("llama.cpp", "rocm"), ("llama.cpp", "cpu"),
                                                ("sglang", "cuda")])
    monkeypatch.setattr(ebt, "_published",
                        lambda engine, variant, digest=None, registry="": (False, "fake"))
    _fake_gh(monkeypatch, before_ids=[1], new_run=None)
    w = _stub_wave(monkeypatch, lambda key, wave: {"run_id": "77", "status": "completed",
                                                   "conclusion": "success"})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main",
               "--gh", "gh"])
    assert rc == 0
    bounds = {(e, a): b for e, a, b in w["seen"]}
    assert bounds[("llama.cpp", "cpu")] == 210
    assert bounds[("llama.cpp", "rocm")] == 210
    assert bounds[("sglang", "cuda")] == 60
    assert "2 engine chains, longest 210 min" in _printed(capsys)


def test_wait_min_override_applies_to_every_arch(monkeypatch):
    """An explicit `--wait-min` still overrides every class bound exactly as before (#2892) — and the
    fan-out bound never widens it: a multi-cell wave is awaited on the override, not on a sum (#3066)."""
    _stub_base(monkeypatch)
    monkeypatch.setattr(ebt.cpp, "repinned_cells",
                        lambda base, root=None: [("llama.cpp", "rocm"), ("llama.cpp", "cpu")])
    monkeypatch.setattr(ebt, "_published",
                        lambda engine, variant, digest=None, registry="": (False, "fake"))
    _fake_gh(monkeypatch, before_ids=[1], new_run=None)
    w = _stub_wave(monkeypatch, lambda key, wave: {"run_id": "77", "status": "completed",
                                                   "conclusion": "success"})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main",
               "--wait-min", "90", "--gh", "gh"])
    assert rc == 0
    assert [b for _e, _a, b in w["seen"]] == [90, 90]


def test_a_cancelled_producer_gets_exactly_one_replacement_then_stops(monkeypatch, capsys):
    """A cancelled producer costs ONE replacement dispatch per cell per run, never a storm (#2892).

    The reopen-driven re-dispatch loop was the other half of the 28-dispatch episode: every reopen
    re-fired the full matrix. Here BOTH waves end cancelled: exactly 2 dispatches for the cell (the
    fan-out wave and the replacement wave), a FAIL naming the replacement, and the trigger stops
    rather than queueing a third producer.
    """
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    _fake_gh(monkeypatch, before_ids=[1], new_run=None)

    def cancelled(key, wave):
        return {"run_id": "77", "status": "in_progress", "conclusion": "cancelled",
                "cause": "producer cancelled — nothing to wait for"}

    w = _stub_wave(monkeypatch, cancelled)
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main", "--gh", "gh"])
    assert rc == 1
    assert len(w["dispatches"]) == 2, "exactly one replacement dispatch per cell per trigger run"
    assert [len(wave) for wave in w["waves"]] == [1, 1]
    out = capsys.readouterr()
    assert "ONE replacement dispatch permitted per cell" in out.out
    assert "producer cancelled — nothing to wait for" in out.err
    assert "the replacement dispatch (issue #2892) also ended cancelled" in out.err


def test_a_guard_refused_producer_is_never_replaced(monkeypatch, capsys):
    """A guard refusal is a policy refusal, not a queue casualty: no replacement dispatch (#2892)."""
    _stub_base(monkeypatch)
    _stub_repin(monkeypatch, engine="llama.cpp")
    _fake_gh(monkeypatch, before_ids=[1], new_run=None)
    w = _stub_wave(monkeypatch, lambda key, wave: {"run_id": "77", "status": "completed",
                                                   "conclusion": "failure", "guard_refused": True})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main", "--gh", "gh"])
    assert rc == 1
    assert len(w["dispatches"]) == 1, "a guard-refused producer must not be re-dispatched"
    assert len(w["waves"]) == 1
    assert "replacement dispatch" not in capsys.readouterr().out


def test_the_replacement_carries_the_consumed_budget(monkeypatch):
    """The replacement is awaited on the cell's TOTAL bound minus what the cancelled attempt consumed
    (`budget * REPLACEMENT_FACTOR - consumed`), not on a fresh full bound (#2892)."""
    _stub_base(monkeypatch)
    monkeypatch.setattr(ebt.cpp, "repinned_cells", lambda base, root=None: [("llama.cpp", "rocm")])
    monkeypatch.setattr(ebt, "_published",
                        lambda engine, variant, digest=None, registry="": (False, "fake"))
    _fake_gh(monkeypatch, before_ids=[1], new_run=None)
    clock = iter([0.0, 30 * 60.0] + [30 * 60.0] * 10)  # t0, then 30 min consumed by attempt one
    monkeypatch.setattr(ebt.time, "time", lambda: next(clock))

    def cancelled(key, wave):
        return {"run_id": "77", "status": "in_progress", "conclusion": "cancelled",
                "cause": "producer cancelled — nothing to wait for"}

    w = _stub_wave(monkeypatch, cancelled)
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main", "--gh", "gh"])
    assert rc == 1
    budget = ebt.WAIT_MIN_BY_ARCH["rocm"]
    seen = [b for _e, _a, b in w["seen"]]
    assert seen == [budget, budget * ebt.REPLACEMENT_FACTOR - 30], \
        "the replacement must carry the remaining total bound, not a fresh one"


# ---------------------------------------------------------------------------
# fan-out wave: dispatch every cell first, then await them all on one shared
# bound (issue #3066)
# ---------------------------------------------------------------------------
def _stub_variants(monkeypatch, variants) -> None:
    monkeypatch.setattr(ebt.cpp, "repinned_cells",
                        lambda base, root=None: [("llama.cpp", v) for v in variants])
    monkeypatch.setattr(ebt, "_published",
                        lambda engine, variant, digest=None, registry="": (False, f"fake/{engine}:{variant}"))


def _dispatch_arch_order(state: dict) -> list[str]:
    return [f.split("=", 1)[1] for argv in _dispatch_argvs(state) for f in argv if f.startswith("arch=")]


def _printed(capsys) -> str:
    """Everything the trigger wrote, stdout and stderr together: FAIL and MISSING VARIANT lines go to
    stderr, the OK lines to stdout, and a verdict check must read both."""
    res = capsys.readouterr()
    return res.out + res.err


def test_a_multi_variant_wave_queues_every_producer_before_awaiting_any_verdict(monkeypatch, capsys):
    """One global push FIFO (engine-build.yml:80) makes a cell-by-cell wave cost the sum of the cells
    queued before it: a four-variant wave must queue all four producers -- cheapest class budget first,
    the rocm tail last -- BEFORE its first read of a producer verdict."""
    _stub_base(monkeypatch)
    _stub_variants(monkeypatch, ["rocm", "vulkan", "cpu", "cuda"])  # unsorted input on purpose
    st = _fake_gh(monkeypatch, before_ids=[1],
                  per_run={rid: {"status": "completed", "conclusion": "success",
                                 "completed_at": "2026-11-17T00:00:00Z"}
                           for rid in ("77", "78", "79", "80")})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main", "--gh", "gh"])
    assert rc == 0
    assert _dispatch_arch_order(st) == ["cpu", "cuda", "vulkan", "rocm"], \
        "the wave must dispatch cheapest-budget cells first with the rocm tail last"
    seq = st["seq"]
    last_dispatch = max(i for i, (kind, _) in enumerate(seq) if kind == "dispatch")
    first_verdict = min(i for i, (kind, target) in enumerate(seq) if kind == "api" and target.isdigit())
    assert last_dispatch < first_verdict, \
        "a wave that awaits a producer before dispatching the next one re-serializes the queue"
    out = capsys.readouterr().out
    chain = 60 + 60 + 150 + 60  # the four llama.cpp publishes queue one behind the other (#6179)
    assert chain < ebt.FANOUT_MAX_MINUTES, "an engine chain must fit inside the ceiling"
    assert out.count(f"await bound {chain} min") == 4, \
        "every cell of a single-engine wave is awaited on that engine's chain, not on the ceiling"


def test_the_arch_filter_narrows_the_wave_without_widening_its_bound(monkeypatch, capsys):
    """`--arch` narrows WHICH cells a wave dispatches; a one-cell wave keeps its own class bound (#2892)
    instead of inheriting a fan-out sum (#3066)."""
    _stub_base(monkeypatch)
    _stub_variants(monkeypatch, ["rocm", "vulkan", "cpu", "cuda"])
    st = _fake_gh(monkeypatch, before_ids=[1],
                  per_run={"77": {"status": "completed", "conclusion": "success",
                                  "completed_at": "2026-11-17T00:00:00Z"}})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main",
               "--gh", "gh", "--arch", "rocm"])
    assert rc == 0
    assert _dispatch_arch_order(st) == ["rocm"], "the filter dispatches only the variant it names"
    printed = _printed(capsys)
    assert f"await bound {ebt.WAIT_MIN_BY_ARCH['rocm']} min" in printed, \
        "a filtered single cell is awaited on its class bound, not on a wave sum"
    assert f"await bound {ebt.FANOUT_MAX_MINUTES} min" not in printed


def test_a_stalled_rocm_tail_expiry_names_the_push_group_holder_and_files_a_missing_variant(monkeypatch, capsys):
    """#3066's measured tail: the cell queued last in the wave is the one the global group starves. Its
    expiry must name the holder that starved it and file the VARIANT as missing -- not claim a tick."""
    _stub_base(monkeypatch)
    _stub_variants(monkeypatch, ["cpu", "rocm"])
    _fake_gh(monkeypatch, before_ids=[1], stall_holder=55,
             per_run={"77": {"status": "completed", "conclusion": "success",
                             "completed_at": "2026-11-17T00:00:00Z"},
                      "78": {"status": "queued", "conclusion": None}})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main",
               "--gh", "gh", "--wait-min", "0"])
    assert rc == 1
    printed = _printed(capsys)
    assert "OK engine=llama.cpp arch=cpu" in printed, "the cheap cell concluded inside the shared bound"
    assert "FAIL engine=llama.cpp arch=rocm" in printed
    assert "wait bound (0 min) expired" in printed
    assert "run 78" in printed and "last status queued" in printed
    assert "STALLED behind engine-build-push group holder run 55" in printed
    assert "MISSING VARIANT engine=llama.cpp arch=rocm" in printed
    assert "`## Not covered`" in printed


def test_the_holder_engine_is_read_from_the_producer_job_names(monkeypatch):
    """#6180: `inputs` is null on dispatched runs, so the holder's engine comes from its job names
    (`engine-build-<engine>-<arch>`), and a run whose producer has not materialised is unknown."""
    _fake_gh(monkeypatch, holder_jobs={"55": ["guard", "matrix", "engine-build-llama-cpp-prism-vulkan"],
                                       "56": ["guard"]})
    assert ebt._run_engine("asimov-agent/llgenie", "gh", "55") == "llama-cpp-prism"
    assert ebt._run_engine("asimov-agent/llgenie", "gh", "56") == ""


def test_a_cell_is_never_blamed_on_another_engine_in_progress_build(monkeypatch, capsys):
    """#6180, measured on PR #6152: the wave's 27 cells all printed the SAME holder — the one run that
    happened to be in progress, a llama.cpp-cuda producer. A llama.cpp rocm tail may only be blamed on
    a run building llama.cpp; an ollama build is not its queue."""
    _stub_base(monkeypatch)
    _stub_variants(monkeypatch, ["rocm"])
    _fake_gh(monkeypatch, before_ids=[1], stall_holder=55,
             holder_jobs={"55": ["guard", "matrix", "engine-build-ollama-cpu"]},
             per_run={"77": {"status": "queued", "conclusion": None}})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main",
               "--gh", "gh", "--wait-min", "0"])
    assert rc == 1
    printed = _printed(capsys)
    assert "FAIL engine=llama.cpp arch=rocm" in printed
    assert "holder run 55" not in printed, \
        "an ollama producer is not the gate a llama.cpp publish is queued behind"
    assert "MISSING VARIANT engine=llama.cpp arch=rocm" in printed


def test_a_same_engine_holder_is_named_and_bound_to_that_engine(monkeypatch, capsys):
    """The flip side of #6180: when the in-progress run IS this engine, the stall is named, with the
    engine it belongs to, so the reader can see which queue the cell is waiting on."""
    _stub_base(monkeypatch)
    _stub_variants(monkeypatch, ["rocm"])
    _fake_gh(monkeypatch, before_ids=[1], stall_holder=55,
             holder_jobs={"55": ["guard", "matrix", "engine-build-llama.cpp-cuda"]},
             per_run={"77": {"status": "queued", "conclusion": None}})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main",
               "--gh", "gh", "--wait-min", "0"])
    assert rc == 1
    printed = _printed(capsys)
    assert "STALLED behind engine-build-push group holder run 55" in printed
    assert "the run holding llama.cpp's publish queue" in printed


def test_the_missing_variant_report_is_not_a_tick_even_when_the_other_cells_are_green(monkeypatch, capsys):
    """A wave that finishes green EXCEPT the starved tail reds the trigger: a build that never produced
    the pinned tag cannot be counted as a tick (#2892 acceptance: "the rocm variant build")."""
    _stub_base(monkeypatch)
    _stub_variants(monkeypatch, ["cpu", "cuda", "rocm"])
    st = _fake_gh(monkeypatch, before_ids=[1],
                  per_run={"77": {"status": "completed", "conclusion": "success",
                                  "completed_at": "2026-11-17T00:00:00Z"},
                           "78": {"status": "completed", "conclusion": "success",
                                  "completed_at": "2026-11-17T00:00:00Z"},
                           "79": {"status": "cancelled", "conclusion": "cancelled",
                                  "completed_at": "2026-11-17T00:00:00Z"},
                           "80": {"status": "cancelled", "conclusion": "cancelled",
                                  "completed_at": "2026-11-17T00:00:01Z"}})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "main", "--gh", "gh"])
    assert rc == 1
    printed = _printed(capsys)
    assert "OK engine=llama.cpp arch=cpu" in printed and "OK engine=llama.cpp arch=cuda" in printed
    assert "FAIL engine=llama.cpp arch=rocm" in printed
    assert "the replacement dispatch (issue #2892) also ended cancelled" in printed
    assert "MISSING VARIANT engine=llama.cpp arch=rocm" in printed
    assert "NOT verified as published" in printed
    rocm = [a for a in _dispatch_argvs(st) if "arch=rocm" in a]
    assert len(rocm) == 2, "one replacement per cell, never a re-queue loop (#2892)"


# --------------------------------------------------------------------------- superseded-head expiry (#5053)
# Measured 2026-12-03: 98 engine-build runs sat queued with `jobs: null` across six head shas, four of
# them heads a later push on the same PR had already replaced. The trigger group is keyed per head sha
# (#1831) and never cancels a live run (#1102), so nothing else expires them.

_DEAD = "aabbccddeeff0000000000000000000000000000"
_LIVE = "1122334455660000000000000000000000000000"


def _roster(ids, branch, sha, status="queued"):
    return [{"id": i, "event": "workflow_dispatch", "status": status, "head_sha": sha,
             "head_branch": branch, "created_at": "2026-12-02T21:01:50Z"} for i in ids]


def test_a_superseded_head_is_decided_by_branch_and_sha_never_by_queue_position():
    """The dispatches a dead head queued are the ones whose sha is not the live head - a run parked
    deep behind the push-group holder is still a dispatch of a head that no longer exists, and a run
    of the live head is never expired no matter how deep it sits (#5053)."""
    roster = _roster(["900", "901"], "fix/x", _DEAD) + _roster(["902"], "fix/x", _LIVE) + \
        _roster(["903"], "fix/y", _DEAD) + \
        [{"id": "904", "event": "workflow_dispatch", "status": "queued", "head_sha": "",
          "head_branch": "fix/x", "created_at": "2026-12-02T21:01:50Z"}]
    dead = {r["id"] for r in ebt.superseded_queued_runs(roster, "fix/x", _LIVE)}
    assert dead == {"900", "901"}, "only this branch's OTHER head shas"
    assert not ebt.superseded_queued_runs(roster, "fix/x", ""), "no live head, nothing to expire"
    assert not ebt.superseded_queued_runs(roster, "", _LIVE), "no branch, nothing to attribute"


def test_the_roster_read_accepts_both_spellings_of_a_waiting_run(monkeypatch):
    """GitHub reports a dispatch parked in a concurrency group as `pending`, not `queued`: the 91
    stale engine-build rows measured on 2026-12-03 all used `pending` and none used `queued`
    (#5053). A sweep keyed on one word alone reads a clogged queue as empty."""
    select = ebt._waiting_select()
    assert 'status == "pending"' in select and 'status == "queued"' in select, "both spellings"
    roster = _roster(["900"], "fix/x", _DEAD, status="pending") + \
        _roster(["901"], "fix/x", _LIVE, status="pending") + \
        _roster(["902"], "fix/x", _DEAD, status="queued")
    _fake_gh(monkeypatch, queued_roster=roster)
    found = ebt._queued_producer_runs("asimov-agent/llgenie", gh="gh")
    assert {r["id"] for r in found} == {"900", "901", "902"}, "a pending row is a waiting row"
    assert {r["id"] for r in ebt.superseded_queued_runs(found, "fix/x", _LIVE)} == {"900", "902"}


def test_a_dead_head_reported_with_the_pending_spelling_is_still_expired(monkeypatch):
    """GitHub reports a dispatch parked in a concurrency group as `pending`: every one of the 91 stale
    engine-build rows measured on 2026-12-03 used that word and none used `queued`. A sweep keyed on
    one spelling alone finds nothing and calls a clogged queue clean (#5053, #5036)."""
    roster = [{"id": "900", "event": "workflow_dispatch", "status": "pending",
               "head_sha": _DEAD, "head_branch": "fix/x", "created_at": "2026-12-02T21:01:50Z"},
              {"id": "901", "event": "workflow_dispatch", "status": "in_progress",
               "head_sha": _DEAD, "head_branch": "fix/x", "created_at": "2026-12-02T21:01:50Z"}]
    _fake_gh(monkeypatch, queued_roster=roster)
    waiting = ebt._queued_producer_runs("asimov-agent/llgenie", gh="gh")
    assert [r["id"] for r in waiting] == ["900"], "pending is waiting, in_progress is not"
    assert [r["id"] for r in ebt.superseded_queued_runs(waiting, "fix/x", _LIVE)] == ["900"]


def test_a_superseded_dispatch_queued_deep_in_the_list_is_still_expired(monkeypatch, capsys):
    """#5044/#5045: a dispatch parked behind the global `engine-build-push` holder is invisible to a
    page-1 read. The expiry walks pages until the list runs out, so depth never hides a dead head."""
    roster = _roster(["900", "901", "902", "903", "904", "905"], "fix/x", _DEAD)
    st = _fake_gh(monkeypatch, queued_roster=roster, page_size=2)
    expired = ebt.expire_superseded_dispatches("asimov-agent/llgenie", "fix/x", _LIVE)
    assert {r["id"] for r in expired} == {"900", "901", "902", "903", "904", "905"}
    assert all(r["action"] == "cancelled" for r in expired)
    pages = [p for _endpoint, p in st["paged_reads"]]
    assert pages == [1, 2, 3, 4], "pages are read until a page comes back empty (#5045)"


def test_a_cancel_refused_because_the_run_already_concluded_is_the_desired_end_state(monkeypatch):
    """GitHub answers `gh run cancel` on a concluded run with `Cannot cancel a workflow run that is
    completed` (#2600). That IS the expiry's goal, so it must not read as a failure."""
    st = _fake_gh(monkeypatch, queued_roster=_roster(["900"], "fix/x", _DEAD),
                  cancel_err="Cannot cancel a workflow run that is completed")
    expired = ebt.expire_superseded_dispatches("asimov-agent/llgenie", "fix/x", _LIVE)
    assert expired[0]["action"] == "already-concluded"
    assert any(k == "cancel" for k, _ in st["seq"]), "the refusal is a real cancel call, not a guess"


def test_a_dry_expiry_names_the_superseded_dispatches_without_cancelling_anything(monkeypatch):
    st = _fake_gh(monkeypatch, queued_roster=_roster(["900", "901"], "fix/x", _DEAD))
    expired = ebt.expire_superseded_dispatches("asimov-agent/llgenie", "fix/x", _LIVE, dry=True)
    assert [r["action"] for r in expired] == ["would-cancel", "would-cancel"]
    assert not any(k == "cancel" for k, _ in st["seq"]), "--dry never touches a live queue"


# --------------------------------------------------------------------------- wave reuse (#5060)
# Measured 2026-12-03 on engine-build (workflow 395994204): 278 dispatch runs in one day, 60 of them
# never concluded, 43 at a single head and 17 at another. The trigger group is keyed per head sha
# (#1831) with cancel-in-progress false (#1102), so a SECOND run at the same head is queued rather than
# refused — and when it starts it dispatches the identical wave.

def test_a_head_with_its_wave_queued_pairs_cells_oldest_first_and_leaves_no_deficit():
    """A cell whose producer is already queued at THIS head awaits that run; another branch's or
    another head's queue is not the wave, and a missing head sha reuses nothing (#5060)."""
    roster = _roster(["900", "901"], "fix/x", _LIVE) + _roster(["902"], "fix/y", _LIVE) + \
        _roster(["903"], "fix/x", _DEAD)
    wave = ebt.open_wave_runs(roster, "fix/x", _LIVE)
    assert [r["id"] for r in wave] == ["900", "901"], "this branch, this head, nothing else"
    cells = [("llama.cpp", "cpu"), ("tensorfold", "cuda")]
    reuse, deficit = ebt.reuse_open_wave(cells, wave)
    assert set(reuse) == set(cells) and deficit == [], "two cells, two queued runs"
    assert reuse[cells[0]] == "900" and reuse[cells[1]] == "901", "oldest queued run first (#917 FIFO)"
    assert not ebt.open_wave_runs(roster, "fix/x", ""), "no live head, nothing to reuse"
    reuse, deficit = ebt.reuse_open_wave(cells, wave[:1])
    assert reuse == {("llama.cpp", "cpu"): "900"}
    assert deficit == [("tensorfold", "cuda")], "the deficit is what still has no producer"


def test_a_second_trigger_run_at_the_same_head_dispatches_nothing_and_awaits_the_queued_wave(monkeypatch, capsys):
    """Two trigger runs at one head must not build the same wave twice: every cell whose producer is
    already queued at that head is awaited, and no `gh workflow run` is issued (#5060)."""
    _stub_base(monkeypatch)
    _stub_variants(monkeypatch, ["cpu", "rocm"])
    roster = _roster(["900", "901"], "fix/x", _LIVE)
    st = _fake_gh(monkeypatch, before_ids=[1], queued_roster=roster,
                  per_run={rid: {"status": "completed", "conclusion": "success",
                                 "completed_at": "2026-12-03T00:00:00Z"} for rid in ("900", "901")})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "fix/x",
               "--head", _LIVE, "--gh", "gh", "--wait-min", "1"])
    assert rc == 0
    assert not _dispatch_argvs(st), "the wave already exists — re-dispatching it is the defect"
    printed = _printed(capsys)
    assert "wave-reuse: 2 of 2 cells already have a producer queued at head " + _LIVE[:12] in printed
    assert "run 900" in printed and "run 901" in printed, "the awaited runs are named, not guessed"


def test_only_the_cells_with_no_queued_producer_join_the_push_queue(monkeypatch, capsys):
    """A partially queued head dispatches the deficit and nothing more: three cells, one queued
    producer, exactly two dispatches — the queue never grows by a whole duplicate wave (#5060)."""
    _stub_base(monkeypatch)
    _stub_variants(monkeypatch, ["cpu", "rocm", "vulkan"])
    roster = _roster(["900"], "fix/x", _LIVE) + _roster(["902"], "fix/x", _DEAD)
    st = _fake_gh(monkeypatch, before_ids=[1], queued_roster=roster,
                  per_run={"900": {"status": "completed", "conclusion": "success",
                                   "completed_at": "2026-12-03T00:00:00Z"},
                           "77": {"status": "completed", "conclusion": "success",
                                  "completed_at": "2026-12-03T00:00:00Z"},
                           "78": {"status": "completed", "conclusion": "success",
                                  "completed_at": "2026-12-03T00:00:00Z"}})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "fix/x",
               "--head", _LIVE, "--gh", "gh", "--wait-min", "1"])
    assert rc == 0
    assert len(_dispatch_argvs(st)) == 2, "the deficit only: one cell already had its producer"
    printed = _printed(capsys)
    assert "wave-reuse: 1 of 3 cells" in printed
    assert [x for k, x in st["seq"] if k == "cancel"] == ["902"], "only the dead head is expired"
    assert "run 900" in printed, "the cell with a queued producer awaits it instead of dispatching"


def test_a_run_at_a_head_the_branch_no_longer_has_dispatches_nothing(monkeypatch, capsys):
    """The other half of #5060: a trigger run queued behind the concurrency group can START after a
    push replaced its head. It names the head it lost, dispatches nothing, and touches nothing."""
    _stub_base(monkeypatch)
    _stub_variants(monkeypatch, ["cpu", "rocm"])
    newer = "ff00ff00ff0000000000000000000000000000"
    st = _fake_gh(monkeypatch, before_ids=[1], live_head=newer,
                  queued_roster=_roster(["900"], "fix/x", _DEAD))
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "fix/x",
               "--head", _LIVE, "--gh", "gh", "--wait-min", "1"])
    assert rc == 0, "a run at a dead head is not a failure — the live head's run does the work"
    assert not _dispatch_argvs(st), "no wave for a head the branch no longer has"
    assert not any(k == "cancel" for k, _ in st["seq"]), "it never reads or prunes the live queue"
    printed = _printed(capsys)
    assert f"head {_LIVE[:12]} of fix/x is superseded by {newer[:12]}" in printed


def test_a_branch_ref_that_answers_nothing_does_not_stop_the_wave(monkeypatch, capsys):
    """Guarding on the branch ref must never cost a needed build: when the ref read answers nothing
    (404, rate limit, detached ref) the run dispatches its full wave as before (#5060)."""
    _stub_base(monkeypatch)
    _stub_variants(monkeypatch, ["cpu", "rocm"])
    st = _fake_gh(monkeypatch, before_ids=[1], queued_roster=[],
                  per_run={"77": {"status": "completed", "conclusion": "success",
                                  "completed_at": "2026-12-03T00:00:00Z"},
                           "78": {"status": "completed", "conclusion": "success",
                                  "completed_at": "2026-12-03T00:00:00Z"}})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "fix/x",
               "--head", _LIVE, "--gh", "gh", "--wait-min", "1"])
    assert rc == 0
    assert len(_dispatch_argvs(st)) == 2, "an unreadable ref is not a reason to skip the wave"
    assert "superseded" not in _printed(capsys)


def test_branch_head_sha_understands_both_shapes_of_the_ref_read(monkeypatch):
    """`gh api --jq .commit.sha` answers a bare sha; a raw REST read answers an object. Both resolve,
    and an empty answer is empty — never a head the run invents (#5060)."""
    live = "abababababab0000000000000000000000000000"
    _fake_gh(monkeypatch, live_head=live)
    assert ebt.branch_head_sha("asimov-agent/llgenie", "fix/x", gh="gh") == live
    _fake_gh(monkeypatch)
    assert ebt.branch_head_sha("asimov-agent/llgenie", "fix/x", gh="gh") == ""


def test_a_push_expires_the_dead_head_before_its_wave_joins_the_queue(monkeypatch, capsys):
    """The lane must not wait behind work its own push made obsolete: expiry runs BEFORE dispatch, and
    only the dead head's runs are cancelled (#5053). One of this head's cells already has a producer
    queued, so it is awaited (#5060) and only the deficit is dispatched."""
    _stub_base(monkeypatch)
    _stub_variants(monkeypatch, ["cpu", "rocm"])
    roster = _roster(["900"], "fix/x", _DEAD) + _roster(["901"], "fix/x", _LIVE)
    st = _fake_gh(monkeypatch, before_ids=[1], queued_roster=roster,
                  per_run={"901": {"status": "completed", "conclusion": "success",
                                   "completed_at": "2026-12-03T00:00:00Z"},
                           "77": {"status": "completed", "conclusion": "success",
                                  "completed_at": "2026-11-17T00:00:00Z"}})
    rc = _run(["check", "--base", _BASE, "--repo", "asimov-agent/llgenie", "--branch", "fix/x",
               "--head", _LIVE, "--gh", "gh", "--wait-min", "1"])
    assert rc == 0
    kinds = [k for k, _ in st["seq"]]
    assert kinds.index("cancel") < kinds.index("dispatch"), "expiry precedes the fan-out"
    assert [x for k, x in st["seq"] if k == "cancel"] == ["900"], "the live head's run is left alone"
    printed = _printed(capsys)
    assert "expired 1 dispatch(es) queued for superseded head(s) of fix/x" in printed
    assert _DEAD[:12] in printed and "run 900" in printed
