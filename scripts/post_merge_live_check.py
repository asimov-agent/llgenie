#!/usr/bin/env python3
"""Post-merge live verification read (issue #2900).

Every landing onto `main` ends with this read: the newest `main` run of each live battery
(`registry-liveness.yml`, `ci-hf-live.yml`) must be `success`, and the committed trend matrix
must still match the vendored trending data (`trend_list_matrix.py --check`, the same seam as
`make -s check-trend-list-matrix`). A red battery or a fingerprint mismatch exits non-zero and
names the trend-refresh action (the #2900/#2901 rule: a `ci-hf-live` red whose diff is
fixture-vs-live trend drift opens or links one trend-refresh issue naming the disagreeing
cells, in the same breath as the landing record); re-running the battery away is forbidden.

Read discipline: `gh` owns the API read (the same seam `queued_run_alarm` uses); the fingerprint
read shells out to the battery's own script, not a second matrix implementation. A stream that
cannot be read exits 2 — never a silent zero. A battery with no completed main run is itself red
("never ran on main"). The cited run must measure the LANDING head: the current `main` tip is read
from the API and a battery whose newest run is headed at a different sha is red — a shared
concurrency group drops queued runs, so a landing can end up with no measurement of its own
(issue #5887). Only names, run ids, event names, head shas and conclusions are printed — never raw
payloads, never token-shaped values (`GITHUB_TOKEN` reaches `gh` through the job environment and
this module never forwards or prints it).

A `main` run that never concluded is not a landing verdict (issue #5886): the batteries share one
concurrency group with `cancel-in-progress: false`, so a push that arrives while a battery is running
queues, and GitHub drops the queued run as `cancelled` the moment the next run in the group starts
(measured 2026-12-04: registry-liveness 47310773975 cancelled at 09:57:46Z, one second after its
successor 47311398526 was created). The read therefore walks past superseded runs to the newest one that
actually ran, reads a cancelled run's own jobs before calling it anything, and reports an in-flight
battery as pending rather than red.

The landing record also reads the agent-image lane back (issue #5945): `publish-agent-image.yml`
fires on a merge that touches the agent wiring, and the read proves that merge actually landed a
publish. The lane is conditional — a landing that touched no wiring path has nothing to prove — and
the wiring set is derived from `scripts/ci_images.py`, the same source `tag("agent")` is hashed
from, never from the YAML.

Usage: post_merge_live_check.py [--repo OWNER/REPO] [--workflow NAME ...] [--no-lane] [--json]
Exit: 0 = every battery green on main + fingerprint matches + the agent lane landed; 1 = a battery
is red on main, the fingerprint mismatched, or the wiring landed without a publish run; 3 = a
battery or the lane is still in flight, so the landing is not yet certifiable; 2 = the read failed.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REPO = "asimov-agent/llgenie"

#: The batteries a landing must read (issue #2900): the registry/engine trend liveness battery
#: and the live trending battery. A new battery is added here once, with its issue.
BATTERIES = ("registry-liveness.yml", "ci-hf-live.yml")

#: The agent-image lane (issue #5945). Conditional, not a battery: it only owes a run when a
#: landing touched an input `tag("agent")` hashes.
AGENT_LANE = "publish-agent-image.yml"
#: The images whose inputs ARE the agent wiring: the agent itself and the test image the agent is
#: built FROM (issue #5915), so a base rebuild counts as wiring too.
WIRING_IMAGES = ("agent", "test")

try:  # the tag's own input list, the single source the wiring set comes from (issue #5945)
    from .ci_images import IMAGES  # type: ignore
except ImportError:  # pragma: no cover - script mode
    from ci_images import IMAGES

#: A conclusion that is a real failure of the battery (issue #5886).
RED_CONCLUSIONS = frozenset({"failure", "timed_out", "startup_failure"})
#: A run that has not concluded yet: an in-flight battery is pending, never red (issue #5886).
#: GitHub spells the not-yet-started state `pending`, a running one `in_progress` (measured: run
#: 47317423286 `status=pending conclusion=null`, run 47311398526 `status=in_progress conclusion=null`).
PENDING_STATES = frozenset({"in_progress", "queued", "pending"})


def _gh(args: list[str]) -> str:
    """`gh` is the API seam (the queued_run_alarm pattern): GET with the query embedded in the
    URL (a `-f` on a GET endpoint makes gh POST, and POSTing the runs-list endpoint 404s),
    status + JSON only, never a raw payload."""
    r = subprocess.run(  # proc-allow: the landing read shells out to gh, the repo's API seam (tracked remainder for #797)
        ["gh", *args], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:2])} failed: {r.stderr.strip()[:160]}")
    return r.stdout


def _matrix_check() -> tuple[bool, str]:
    """The fingerprint read: the battery's own hermetic seam (`trend_list_matrix.py --check`)."""
    r = subprocess.run(  # proc-allow: the fingerprint read reuses scripts/trend_list_matrix.py rather than re-implementing matrix()
        [sys.executable, str(REPO_ROOT / "scripts" / "trend_list_matrix.py"), "--check"],
        capture_output=True, text=True, timeout=300)
    line = ((r.stdout or "") + (r.stderr or "")).strip().splitlines()
    return r.returncode == 0, (line[0][:200] if line else "")


def wiring_paths() -> list[str]:
    """Every repo path the agent tag hashes (issue #5945).

    Derived from `scripts/ci_images.py`, the module `tag("agent")` is computed from, so the lane's
    trigger filter and the tag's inputs can never disagree in the gate's own reading.
    """
    paths: set[str] = set()
    for name in WIRING_IMAGES:
        dockerfile, extra = IMAGES[name]
        paths.add(dockerfile)
        paths.update(extra)
    return sorted(paths)


def wiring_landing(root: Path = REPO_ROOT) -> str:
    """The newest landing on this tree that touched the agent wiring ('' when none exists)."""
    r = subprocess.run(  # proc-allow: git answers which landing moved the agent wiring (issue #5945)
        ["git", "log", "-1", "--format=%H", "HEAD", "--", *wiring_paths()],
        capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"git log for the wiring landing failed: {r.stderr.strip()[:160]}")
    return (r.stdout or "").strip().splitlines()[0] if (r.stdout or "").strip() else ""


def _ancestor(ancestor: str, head: str) -> bool:
    """git's own answer to "is `ancestor` at or before `head`"."""
    r = subprocess.run(  # proc-allow: git is the ancestry seam for the lane verdict (issue #5945)
        ["git", "merge-base", "--is-ancestor", ancestor, head],
        capture_output=True, text=True, timeout=120)
    return r.returncode == 0


def lane_verdict(repo: str, *, run_reader=None, ancestor=None, wiring: str = "") -> dict:
    """Green / red / pending for the publish-agent-image lane (issue #5945).

    The lane is conditional: a landing that touched no wiring path owes no publish. When the wiring
    did land, the newest publish run must have measured that landing (or a descendant of it) and
    concluded success — otherwise the published `llgenie/agent:latest` is not this tree's agent,
    which is exactly the state issue #5945 was filed about.
    """
    if not wiring:
        return {"workflow": AGENT_LANE, "run_id": None, "event": None, "conclusion": None,
                "head_sha": None, "state": "green", "green": True,
                "note": "no landing has touched the agent wiring, so no publish is owed"}
    runs = (run_reader or main_runs)(repo, AGENT_LANE)
    if not runs:
        return {"workflow": AGENT_LANE, "run_id": None, "event": None, "conclusion": None,
                "head_sha": None, "wiring_sha": wiring, "state": "red", "green": False,
                "note": f"the landing that changed the agent wiring ({wiring[:12]}) triggered no "
                        f"{AGENT_LANE} run on main: the published :latest cannot match this tree "
                        f"(issue #5945); the human override is the dispatch (#2935)"}
    is_ancestor = ancestor or _ancestor
    for run in runs:
        status, conclusion = run.get("status"), run.get("conclusion")
        if status in PENDING_STATES or conclusion is None:
            return {**run, "workflow": AGENT_LANE, "wiring_sha": wiring,
                    "state": "pending", "green": False,
                    "note": f"run {run['run_id']} is still in flight (issue #5886)"}
        if conclusion == "success":
            head = run.get("head_sha") or ""
            if head and not is_ancestor(wiring, head):
                return {**run, "workflow": AGENT_LANE, "wiring_sha": wiring,
                        "state": "red", "green": False,
                        "note": f"run {run['run_id']} measured head {head[:12]}, which predates the "
                               f"wiring landing {wiring[:12]} — the published :latest is not this "
                               f"tree's agent wiring (issue #5945)"}
            return {**run, "workflow": AGENT_LANE, "wiring_sha": wiring,
                    "state": "green", "green": True, "note": ""}
        if conclusion in RED_CONCLUSIONS:
            return {**run, "workflow": AGENT_LANE, "wiring_sha": wiring,
                    "state": "red", "green": False, "note": f"conclusion {conclusion}"}
        return {**run, "workflow": AGENT_LANE, "wiring_sha": wiring,
                "state": "red", "green": False, "note": f"unrecognised conclusion {conclusion}"}
    return {"workflow": AGENT_LANE, "run_id": None, "event": None, "conclusion": None,
            "head_sha": None, "wiring_sha": wiring, "state": "red", "green": False,
            "note": "every main run of the lane has concluded without publishing (issue #5945)"}


def main_runs(repo: str, workflow: str) -> list[dict]:
    """Every run of `workflow` headed at `main`, newest first. The supersession is the evidence
    (issue #5886): reading only the newest run that "completed" reads a run GitHub dropped while it
    was queued in the workflow's concurrency group."""
    rows = json.loads(_gh(["api", "-X", "GET",
                           f"/repos/{repo}/actions/workflows/{workflow}/runs?branch=main&per_page=20"]))
    out = []
    for run in rows.get("workflow_runs", []):
        if run.get("head_branch") == "main":
            # the LIST endpoint names its fields `id`/`event` (only the single-run GET has run_id)
            out.append({"run_id": run.get("id"), "event": run.get("event"),
                        "conclusion": run.get("conclusion"), "status": run.get("status"),
                        "head_sha": run.get("head_sha", "")})
    return out


def main_tip(repo: str) -> str:
    """The head the landing is certifying — `main` as the API sees it, never the local checkout."""
    return json.loads(_gh(["api", "-X", "GET", f"/repos/{repo}/commits/main"])).get("sha", "")


def jobs_failed(repo: str, run_id: int) -> bool:
    """A `cancelled` run says nothing until its own jobs are read (issue #5886): registry-liveness
    run 47310773975 is `cancelled` while its only job `ci-verdict` is `completed success`."""
    doc = json.loads(_gh(["api", "-X", "GET",
                          f"/repos/{repo}/actions/runs/{run_id}/jobs?per_page=100"]))
    return any(job.get("conclusion") in RED_CONCLUSIONS for job in doc.get("jobs", []))


def battery_verdict(repo: str, workflow: str, *, run_reader=None, job_reader=None,
                    tip: str = "") -> dict:
    """Green / red / pending for one battery, walking past runs the concurrency group dropped.

    A green run certifies the landing only if it measured the landing head (issue #5887): a shared
    concurrency group lets a sibling head's run answer for a merge that never had a run of its own.
    """
    runs = (run_reader or main_runs)(repo, workflow)
    if not runs:
        return {"workflow": workflow, "run_id": None, "event": None, "conclusion": None,
                "head_sha": None, "state": "red", "green": False, "superseded": [],
                "note": "battery never completed a run on main"}
    failed_job = job_reader or (lambda repo_, run_id: jobs_failed(repo_, run_id))
    superseded: list[int] = []
    for run in runs:
        status, conclusion = run.get("status"), run.get("conclusion")
        if status in PENDING_STATES or conclusion is None:
            return {**run, "workflow": workflow, "state": "pending", "green": False,
                    "superseded": superseded,
                    "note": f"run {run['run_id']} is still in flight (issue #5886)"}
        if conclusion == "success":
            if tip and run.get("head_sha") and run["head_sha"] != tip:
                return {**run, "workflow": workflow, "state": "red", "green": False,
                        "superseded": superseded,
                        "note": f"run {run['run_id']} measured head {run['head_sha'][:12]}, not the "
                               f"landing head {tip[:12]} — this landing has no battery run of its "
                               f"own (issue #5887)"}
            return {**run, "workflow": workflow, "state": "green", "green": True,
                    "superseded": superseded,
                    "note": f"superseded {', '.join(str(r) for r in superseded)}" if superseded else ""}
        if conclusion in RED_CONCLUSIONS:
            return {**run, "workflow": workflow, "state": "red", "green": False,
                    "superseded": superseded, "note": f"conclusion {conclusion}"}
        if conclusion == "cancelled":
            if failed_job(repo, run["run_id"]):
                return {**run, "workflow": workflow, "state": "red", "green": False,
                        "superseded": superseded,
                        "note": "cancelled run had a failed job (issue #5886)"}
            superseded.append(run["run_id"])
            continue
        return {**run, "workflow": workflow, "state": "red", "green": False,
                "superseded": superseded, "note": f"unrecognised conclusion {conclusion}"}
    return {"workflow": workflow, "run_id": None, "event": None, "conclusion": None,
            "head_sha": None, "state": "red", "green": False, "superseded": superseded,
            "note": "every main run of this battery was dropped while queued (issue #5886)"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", default=DEFAULT_REPO)
    ap.add_argument("--workflow", action="append", choices=list(BATTERIES),
                    help="restrict the read to named batteries (default: all)")
    ap.add_argument("--no-lane", action="store_true",
                    help="skip the publish-agent-image lane read (issue #5945); the batteries alone")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    batteries = args.workflow or list(BATTERIES)
    try:
        tip = main_tip(args.repo)
        verdicts = [battery_verdict(args.repo, wf, tip=tip) for wf in batteries]
        wiring = "" if args.no_lane else wiring_landing()
        lane = None if args.no_lane else lane_verdict(args.repo, wiring=wiring)
    except Exception as exc:  # noqa: BLE001  (a stream that cannot be read is exit 2, never silent zero)
        print(f"post-merge-live-check: CANNOT READ ({exc})", file=sys.stderr)
        return 2

    ok, note = _matrix_check()
    fp = {"fingerprint": "check-trend-list-matrix", "green": ok, "note": note}

    if args.json:
        print(json.dumps({"repo": args.repo, "batteries": verdicts,
                          "lane": lane, "fingerprint": fp}))
    else:
        for v in verdicts:
            print(f"post-merge-live-check: {v['workflow']} run={v['run_id']} event={v['event']} "
                  f"conclusion={v['conclusion']} state={v['state']} "
                  f"head={(v.get('head_sha') or '')[:12]} green={int(v['green'])}"
                  + (f" superseded={','.join(str(r) for r in v['superseded'])}" if v["superseded"] else "")
                  + (f" note={v['note']}" if v["note"] else ""))
        if lane is not None:
            print(f"post-merge-live-check: lane {lane['workflow']} run={lane['run_id']} "
                  f"conclusion={lane['conclusion']} state={lane['state']} "
                  f"head={(lane.get('head_sha') or '')[:12]} "
                  f"wiring={(lane.get('wiring_sha') or '')[:12]} green={int(lane['green'])}"
                  + (f" note={lane['note']}" if lane["note"] else ""))
        print(f"post-merge-live-check: {fp['fingerprint']} green={int(fp['green'])}"
              + (f" note={fp['note']}" if fp["note"] else ""))

    if all(v["green"] for v in verdicts) and fp["green"] and (lane is None or lane["green"]):
        print("post-merge-live-check: OK — batteries green on main, trend matrix matches the "
              "vendored trending, and the agent-image lane landed for the wiring that moved "
              "(the live trending truth is the ci-hf-live verdict above)")
        return 0
    if any(v["state"] == "red" for v in verdicts) or not fp["green"] or (lane and lane["state"] == "red"):
        print("post-merge-live-check: NOT DONE — a battery is red on main, the trend matrix "
              "drifted, or the agent wiring landed without a publish run; open (or link) one "
              "trend-refresh issue naming the disagreeing cells, and land nothing on main over a "
              "red battery (issue #2900; the staleness home is #2901; the lane rule is #5945)")
        return 1
    print("post-merge-live-check: PENDING — a battery is still in flight, so the landing is not yet "
          "certifiable; read it again once that run concludes (a run dropped while queued is not a "
          "failed battery, issue #5886)")
    return 3


if __name__ == "__main__":
    sys.exit(main())
