"""Flag a dispatched run that instantiates ZERO jobs and sits `pending` far too long (issue #1410).

`queued_run_alarm` (issue #254) scans a run's JOB ROWS for stuck `queued` jobs. A run whose
workflow instantiates no jobs at all — a runner-starvated dispatch, e.g. `engine-build` vllm-cuda
with no large/self-hosted runner — has `jobs.total_count == 0`, so the alarm's job-row scan sees
nothing and reports "no job has been queued longer than 30 minutes" while the run stays `pending`
forever. This is the RUN-LEVEL complement: it lists the repo's `queued`, `pending` and `in_progress`
runs and flags the ones that have been `pending`/`queued` for longer than `--minutes` with **zero**
jobs instantiated, naming the run id, head sha, created time and the workflow. `ci_verdict` (line ~100)
only pagination-warns when `total_count > len(jobs)`; `check_workflows` only catches a
`completed/failure` zero-job run (a workflow rejected at LOAD); neither sees a zero-job run still
`pending`.

STATUS VOCABULARY (issue #5036, measured 2026-12-03 at head 9ba8435c723f): GitHub answers a dispatch
that has not started with `status=pending`, not `queued` — `gh run list --status queued` returned 2
rows while `--status pending` returned 40, 21 of them `engine-build` dispatches for PR #5013's head
`e8676e4f27a2` aged up to 6.3 h with an empty jobs array. A scan limited to `queued`/`in_progress`
never fetches them, so the gate printed the benign line over runs it exists to name. All three
statuses are now read and deduped by run id.

Measurement (2026-11-01, #1410): run 41321206783 (event workflow_dispatch, head f41685f3,
engine-build.yml) was `pending`/`queued` with `jobs.total_count == 0` from 15:26:09Z until it was
cancelled at 15:47:45Z; the `engine-build-push` concurrency group was empty (no other run held it)
and the runner pool read returned 403 (no runner matched `vllm-cuda`). Nothing named this run.

Exit codes: 0 = no STRANDED zero-job run (queued-behind zero-job runs are benign), 1 = at least one
stranded, 2 = the GitHub read failed.

THE DISCRIMINATOR (issue #1704): `jobs.total_count == 0` alone is NOT a "no runner matched" claim.
`engine-build` serialises every build per `engine × arch` concurrency group (#917,
`cancel-in-progress: false`), so a `workflow_dispatch` run queued behind a sibling holding the same
group reads `queued`, zero jobs, past the threshold — but it is QUEUEING, not stranded, and six
consecutive filings mis-named it as "no runner matched labels" (#1473/#1536/#1569/#1699/#1700/#1701,
all true false positives). A run is only the genuine #1410 case when its concurrency group is FREE —
no same-workflow run is `in_progress` holding it — AND the zero jobs persist. A sibling that is
`in_progress` with ZERO jobs is NOT a holder: it never got a runner, so it holds nothing, and the
runs queued behind it are stranded (issue #5889, measured 2026-12-04 at main 0d2e69e0e9: engine-build
runs 47301348492 and 47301503725 frozen at 08:52:40Z and 09:05:19Z with an empty jobs array while
eight dispatches created 10:04:13Z–10:07:46Z stayed `pending` behind them and the gate printed the
benign line). This module classifies
each zero-job run, keeps the queued-behind ones out of the report, files only the stranded ones, and
FORCES a stranded run's head RED via the `ci-verdict` check-run path (a `pending` run has no decision,
and no-decision is already red — see `scripts/ci_scope.py::verify`), so a truly-unrunnable dispatch
surfaces as a failed check with a reason instead of an eternal `pending` that reads like a working
matrix (#1704). The monitor workflow carries `checks: write` so the RED check-run can land.

CLEARING, not just naming (`--cancel-stranded`): naming a stranded run once and then skipping it on
every later monitor run (the already-filed dedupe) leaves the zombie `pending` forever — GitHub does
not evict a zero-job run by itself, and the original #1410 case was ended only by a manual cancel.
Measured 2026-11-12: the 08:23 monitor filing named five runs (issues #2520-#2525) created 2026-11-11
20:33Z/20:47Z on branches whose PRs (#2500, #2507) merged that same evening; twelve hours later four
were STILL `queued` with zero jobs and `updated_at` frozen at creation, and `gh run cancel` refused
them claiming they were "completed" while the run list still showed `queued`. Meanwhile a live
engine-build job (43149786553 `engine-build-strata-cuda`) waited ~7h behind them for a runner. So with
`--cancel-stranded` the monitor CANCELS each stranded run — including already-filed ones (the dedupe
covers filing/RED only) — after re-reading the run's jobs: a run whose jobs instantiated since
classification (a runner finally arrived) is SKIPPED, never cancelled (the #1822/#1823 live-compile
class). A cancel that races a conclusion ("...is completed") is benign, not a delivery failure.

ZOMBIE RETIREMENT (issue #2600, measured 2026-11-13 on main 2180f3cec): the cancel refusal is not
always a race. Five 2026-11-11 runs (43096752613, 43096752703, 43098130674, 43098130679,
43098130785) are PHANTOM records: the run list AND the single-run REST row both still report
`status=queued, conclusion=null, updated_at == created_at` twelve days after GitHub ended them,
while the cancel endpoint answers `Cannot cancel a workflow run that is completed` — the cancel
answer is the only endpoint that tells the truth about them. `DELETE /actions/runs/{id}`, GitHub's
designed cleanup for runs pending > 24 h with no jobs, returns 403 for every write-level identity
this monitor carries (andyholst collaborator and `github.token` alike), so the phantoms stay in the
list forever. Without retirement the gate is PERMANENTLY RED and every scan re-faces the same
zombies — the mechanism that produced the #2584–#2588 issue spam. Retirement: a fix-mode cancel
refused with `already completed` confirms the run CONCLUDED and records it with the marker
`<!-- zero-job-zombie-retired: run N -->` as a row of ONE batch retirement issue (issue #6547: one scan
filed 27 issues, one run each, the shape issue #2600 was written to stop); every later scan (read or
fix mode) reads the markers (issues open OR closed) and reports matching candidates as
zombie-retired — named, never counted, never cancelled, never filed, never forced RED. A run that
is still genuinely queued/in_progress with zero jobs, or cancelled/skipped at cancel time, stays a
live starvation finding exactly as before (#1410/#1704).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ci_scope  # noqa: E402  the verdict grammar + the check-run payload this monitor posts
import issue_body  # noqa: E402  (the one issue shape, #745)
from proc import run_ok  # noqa: E402  the subprocess policy seam (issue #797)

MARKER = "zero-job-pending"
ZOMBIE_MARKER = "zero-job-zombie-retired"
#: One issue per retirement class (issue #6547): the batch body carries every run's marker.
BATCH_MARKER = "zero-job-retirement-batch"


def _run_marker(run_id: int) -> str:
    """The dedupe marker for one RUN: a newly stuck run is news, the same run is not."""
    return f"<!-- {MARKER}: run {run_id} -->"


def _zombie_marker(run_id: int) -> str:
    """The RETIREMENT marker for one confirmed-concluded phantom (issue #2600): permanent knowledge."""
    return f"<!-- {ZOMBIE_MARKER}: run {run_id} -->"


def zombie_retired_run_ids(repo: str) -> set[int]:
    """Run ids already retired by a confirmed conclusion (issue #2600).

    The retirement record lives in an issue marker because no token the monitor carries may delete
    the phantom run row (403 admin-only). Retirement is PERMANENT knowledge, so the read covers
    issues open OR closed — unlike the stranded-issue dedupe, which asks about open work.
    """
    try:
        found = json.loads(_gh(["issue", "list", "--repo", repo, "--state", "all", "--limit", "300",
                                "--search", f"{ZOMBIE_MARKER} in:body", "--json", "body"]) or "[]")
    except (RuntimeError, ValueError):
        return set()
    ids: set[int] = set()
    for issue in found:
        for m in re.finditer(rf"{ZOMBIE_MARKER}: run (\d+)", issue.get("body") or ""):
            ids.add(int(m.group(1)))
    return ids


def _gh(args: list[str]) -> str:
    r = run_ok(["gh", *args])
    if r.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout


def _instantiated_jobs(repo: str, rid: int, cache: dict[int, int]) -> int:
    """How many jobs run `rid` has instantiated, read at most once per run (issue #5889).

    `gh run view --json jobs` returns the `jobs` ARRAY with no `total_count` key (measured
    2026-11-06, run 42141213441): the array length is the honest total. The cache means the holder
    test reuses the read a candidate already paid for instead of issuing a second round-trip.
    """
    if rid in cache:
        return cache[rid]
    try:
        jobs = json.loads(_gh(["run", "view", str(rid), "--repo", repo, "--json", "jobs"]) or "{}")
    except (RuntimeError, ValueError):
        cache[rid] = 0
        return 0
    total = len((jobs.get("jobs") if isinstance(jobs, dict) else None) or [])
    cache[rid] = total
    return total


def _age_minutes(created: str | None, now: dt.datetime) -> float | None:
    """Minutes since a run's creation. GitHub sets created_at when the dispatch is accepted."""
    if not created:
        return None
    try:
        t = dt.datetime.strptime(created, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    except ValueError:
        try:
            t = dt.datetime.fromisoformat(created.replace("Z", "+00:00"))
        except ValueError:
            return None
    return round((now - t).total_seconds() / 60.0, 1)


def _frozen_minutes(updated: str | None, now: dt.datetime) -> float | None:
    """Minutes since a run row was last touched by GitHub.

    A run that instantiated jobs has an `updated_at` that moves with its jobs; a run that never got a
    runner keeps the timestamp it was created with (measured 2026-11-12: four zero-job runs frozen at
    their creation time for 12 hours). `updated_at` missing falls back to nothing known.
    """
    return _age_minutes(updated, now)


def _sibling_is_holder(repo: str, sibling: dict, minutes: float, now: dt.datetime,
                       cache: dict[int, int]) -> bool:
    """Does an `in_progress` sibling actually hold the concurrency group (issue #5889)?

    It holds it if it instantiated jobs, or if it is still young — a dispatch that has not yet got a
    runner but was touched recently is queueing like the run behind it, and calling it a zombie is
    exactly the #1704 false-positive class. A sibling with ZERO jobs whose row has been frozen past
    the threshold is a zombie: it holds nothing, and every run queued behind it is stranded.
    """
    if _instantiated_jobs(repo, sibling["databaseId"], cache):
        return True
    frozen = _frozen_minutes(sibling.get("updatedAt") or sibling.get("createdAt"), now)
    return frozen is None or frozen < minutes


def zero_job_pending_runs(repo: str, minutes: float = 30.0, now: dt.datetime | None = None,
                          limit: int = 100,
                          retired: frozenset[int] = frozenset(),
                          stats: dict | None = None) -> tuple[list[dict], list[dict]]:
    """Runs in this repo still `queued`/`pending`/`in_progress` with zero jobs, past `minutes`.

    Returns `(findings, zombies)`. A candidate whose id is in `retired` — a retirement record filed
    by an earlier confirmed conclusion (issue #2600) — joins `zombies`: reported by name, never
    counted, no `run view` round-trip spent on it.

    A zero-job run is STRANDED when no sibling of the same workflow+branch is currently `in_progress`
    with the same concurrency intent — it should have got a runner and did not (issue #1410). It is
    QUEUED when a sibling is already running the same (workflow, branch) pair: engine-build serialises
    per engine×arch concurrency group (#917) and the later dispatch legally waits with zero jobs until
    its turn. The discriminator keeps a queued run OUT of the report so "no runner matched the labels"
    is never filed for a run that is simply waiting its turn — the 6/6-false-positive reactor class
    (#1704). A sibling counts as a holder only while it has jobs or is still fresh: an `in_progress`
    sibling frozen at zero jobs past the threshold is a zombie and holds nothing, so the runs behind
    it are stranded (issue #5889).
    """
    now = now or dt.datetime.now(dt.timezone.utc)
    seen: set[int] = set()
    candidates: list[dict] = []
    # (workflow, branch) -> its `in_progress` siblings. A LIST OF ROWS, not a set of ids, because the
    # holder test needs each sibling's job count and freshness (issue #5889).
    holders: dict[tuple[str, str], list[dict]] = {}
    job_counts: dict[int, int] = {}
    # GitHub spells a dispatch that has not started `pending`, not `queued` (issue #5036): reading
    # only `queued`/`in_progress` leaves the #1410 class unfetched, so the gate reports the benign
    # line over 40 zero-job `pending` rows. All three statuses are read; `seen` dedupes a run that
    # two filters surface, so it is classified — and its jobs read — exactly once.
    for status in ("queued", "pending", "in_progress"):
        runs = json.loads(_gh(["run", "list", "--repo", repo, "--status", status,
                               "--limit", str(limit),
                               "--json", "databaseId,workflowName,headBranch,headSha,createdAt,updatedAt,url,status"])
                          or "[]")
        for run in runs:
            rid = run.get("databaseId")
            if rid is None or rid in seen:
                continue
            seen.add(rid)
            if status == "in_progress":
                # A running sibling is the CANDIDATE holder: anything else with the same
                # (workflow, branch) may be queued behind it. Whether it really holds the group is
                # decided by its job count (issue #5889) — a sibling with zero jobs never got a
                # runner and is holding nothing.
                key = (run.get("workflowName", ""), run.get("headBranch", ""))
                holders.setdefault(key, []).append(run)
            candidates.append(run)
    if stats is not None:
        stats["scanned"] = len(seen)
    out: list[dict] = []
    zombies: list[dict] = []
    for run in candidates:
        key = (run.get("workflowName", ""), run.get("headBranch", ""))
        # A QUEUED run behind an in_progress sibling that HOLDS the same concurrency group is waiting
        # its turn, not short of runners — the benign #917 serialisation case (#1704). A sibling that
        # is `in_progress` with ZERO jobs holds nothing: it never got a runner, so the run behind it
        # is stranded too (issue #5889, measured 2026-12-04: eight engine-build dispatches queued
        # behind three frozen zero-job runs while the gate reported nothing). An IN_PROGRESS run with
        # zero jobs is itself the stalled one: it took the group and still instantiated nothing, so it
        # stays a candidate. This key is computed before the jobs read so the queued skip never pays a
        # `run view` round-trip for a run that is not a candidate at all.
        if run.get("status") in ("queued", "pending") and key in holders:
            if any(_sibling_is_holder(repo, sibling, minutes, now, job_counts)
                   for sibling in holders[key]):
                if stats is not None:
                    stats["queued_behind"] = stats.get("queued_behind", 0) + 1
                continue
            if stats is not None:
                stats.setdefault("zombie_holders", set()).update(
                    s.get("databaseId") for s in holders[key])
        rid = run.get("databaseId")
        if rid is None:
            continue
        if rid in retired:
            # A retirement record confirmed this run concluded earlier (issue #2600): the stale list
            # row reappears forever, but it is no longer a finding. Named, never counted.
            zombies.append({"run": rid,
                            "workflow": run.get("workflowName", ""),
                            "branch": run.get("headBranch", ""),
                            "head": (run.get("headSha") or "")[:12],
                            "created": run.get("createdAt", ""),
                            "url": run.get("url", "")})
            if stats is not None:
                stats["retired"] = stats.get("retired", 0) + 1
            continue
        total = _instantiated_jobs(repo, rid, job_counts)
        if total != 0:
            # A run whose jobs array is non-empty has instantiated jobs and is NOT this monitor's
            # zero-job case, however long it has run (a live 2h compile must never be named a
            # "no runner matched" false positive — the #1822/#1823 class).
            continue
        age = _age_minutes(run.get("createdAt"), now)
        if age is None or age < minutes:
            continue
        out.append({"run": rid,
                    "workflow": run.get("workflowName", ""),
                    "branch": run.get("headBranch", ""),
                    "head": (run.get("headSha") or "")[:12],
                    "head_sha": (run.get("headSha") or ""),
                    "created": run.get("createdAt", ""),
                    "url": run.get("url", ""),
                    "minutes": age})
        if stats is not None:
            stats["stranded"] = stats.get("stranded", 0) + 1
    return sorted(out, key=lambda r: -r["minutes"]), zombies


def render(rows: list[dict], minutes: float) -> str:
    """The report a human reads: which dispatched runs never got a single job."""
    if not rows:
        return f"no run has been pending/queued longer than {minutes:.0f} minutes with zero jobs"
    lines = [f"{len(rows)} run(s) pending/queued longer than {minutes:.0f} minutes with ZERO jobs:", ""]
    for r in rows:
        lines.append(f"  {r['minutes']:7.1f} min  run {r['run']}  {r['workflow']}  "
                     f"branch={r['branch']}  head {r['head']}  created {r['created']}")
    lines += ["",
              "A dispatched run that instantiates NO jobs stays `pending` with no alarm: "
              "`queued_run_alarm` scans job rows (there are none) and `run-failure-reactor` needs a "
              "failure/cancelled/timed_out conclusion (a pending run has none). A runner that never "
              "arrives for the requested labels, or a missing/offline self-hosted runner, is the usual "
              "cause — see issue #1410."]
    return "\n".join(lines)


def already_filed(repo: str, rid: int) -> bool:
    """Has run `rid` already been reported (its dedupe marker is in an open issue's body)?"""
    try:
        found = json.loads(_gh(["issue", "list", "--repo", repo, "--state", "open",
                                "--search", f"{rid} in:body", "--json", "body"]) or "[]")
    except (RuntimeError, ValueError):
        return False
    return any(_run_marker(rid) in (i.get("body") or "") for i in found)


def _how_steps(r: dict, cancel_action: tuple[str, str] | None) -> list[str]:
    """`How we fix it` for a per-run zombie issue, honest about what the monitor actually did.

    With `--cancel-stranded` the cancel runs BEFORE filing, so the body states the real outcome
    (cancelled / skipped-because-a-runner-arrived / already-concluded-race / failed) instead of a
    promise the monitor may not have kept. Without the flag, only the manual steps are named.
    """
    rid = r["run"]
    action, why = cancel_action or ("", "")
    steps: list[str] = []
    if action == "cancelled":
        steps.append(
            f"Automatic remedy (monitor with `--cancel-stranded`): run {rid} has **already been "
            "cancelled** — the monitor re-read its jobs first, so a run whose runner finally "
            "arrived would have been skipped, never killed. GitHub does not evict a zero-job run "
            "by itself, and naming one without clearing it leaves the zombie in the queue starving "
            "live work (measured 2026-11-12: named 08:23Z, still queued 12:19Z)."
        )
    elif action == "skipped":
        steps.append(
            f"Automatic remedy: the monitor's cancel was **skipped** — {why}. The run got its "
            "runner at cancel time and is no longer a zero-job run."
        )
    elif action == "already":
        steps.append(
            f"Automatic remedy: the cancel raced a conclusion — GitHub had already ended run {rid} "
            "before the cancel was issued; nothing is left pending."
        )
    elif action == "failed":
        steps.append(
            f"Automatic remedy FAILED: {why} — the cancel did not land; a manual "
            f"`gh run cancel {rid} --force` is required."
        )
    steps.append("Match a runner to the requested labels (a self-hosted runner is offline/unregistered, "
                 "or the account's hosted-runner capacity for that OS is exhausted).")
    steps.append("Re-dispatch the run (or the workflow it belongs to) once a runner exists — a cancelled "
                 "zero-job run does not restart by itself.")
    return steps


def file_one_issue(repo: str, r: dict, body: str, dry: bool = False,
                   cancel_action: tuple[str, str] | None = None) -> str:
    """File ONE deduped issue for a stuck run; "" when filed or already open.

    Files once per run (marker in the body), idempotent: a run already reported is not reported
    again. Returns the failure reason otherwise, so the monitor can be loud about a report that
    did not land (a delivery that fails is worse than no alarm, #294)."""
    rid = r["run"]
    try:
        found = json.loads(_gh(["issue", "list", "--repo", repo, "--state", "open",
                                "--search", f"{rid} in:body", "--json", "body"]) or "[]")
    except (RuntimeError, ValueError):
        found = []
    if any(_run_marker(rid) in (i.get("body") or "") for i in found):
        return ""
    if dry:
        return ""
    text = issue_body.render(
        problem=(
            f"A dispatched run instantiates **zero jobs** and stays `pending`/`queued` past the "
            f"freshness threshold: `{r['workflow']}` on `{r['branch']}` (head {r['head']}, "
            f"created {r['created']}). No runner matched the requested labels and nothing named "
            f"the run."
        ),
        why=(
            "GitHub does not fail a run whose workflow instantiates no jobs — it stays `pending` "
            "indefinitely, `queued_run_alarm` scans job rows (there are none) and reads clean, and "
            "`run-failure-reactor` needs a failure/cancelled/timed_out conclusion a pending run "
            "does not have. A stuck dispatch becomes an eternal 'pending' that looks like work in "
            "progress (issue #1410)."
        ),
        how=_how_steps(r, cancel_action),
        benefit=(
            "A runner-starved dispatch becomes ONE filed work item naming the run, instead of a "
            "silent pending placeholder nobody can distinguish from a working matrix."
        ),
        acceptance=[
            "the run named below instantiates its jobs and concludes",
            "a zero-job `pending` run is never reported a second time",
        ],
        technical=[f"run: `{rid}`", f"threshold: pending/queued longer than past the --minutes threshold", body],
    )
    title = f"ci: run {rid} instantiates zero jobs and stays pending — no runner matched the labels"
    rq = run_ok(["gh", "issue", "create", "--repo", repo, "--title", title,
                 "--body", f"{text}\n\n_{_run_marker(rid)}_"])
    if rq.returncode != 0:
        return f"issue create for run {rid} failed ({rq.returncode}): {rq.stderr.strip()}"
    return ""


def force_red_verdict(repo: str, r: dict) -> str:
    """Force a stranded run's head RED via the `ci-verdict` check-run path; "" on success.

    A `pending`/`queued` zero-job run publishes no scope decision — and `scripts/ci_scope.py::verify`
    reds "no decision" (a skipped selected job OR no decision is already red). But the run never
    COMPLETES, so `ci-verdict`'s own `workflow_run: [completed]` hook never fires on it. This posts the
    same `ci-verdict` check-run payload the verdict would post, so a runner-starvated head that never
    completes still surfaces as a FAILED check with a reason instead of an eternal `pending`.
    Idempotent: posting the same check-run name again just updates it (the check already exists after
    the first filing). Returns the failure reason otherwise, so delivery is loud (#294).
    """
    head = (r.get("head_sha") or "")
    if not head:
        return f"run {r['run']} has no head sha — cannot force the verdict check-run"
    lines = [
        f"[zero-job-pending] run {r['run']} {r['workflow']} head={head[:7]} conclusion=pending "
        f"(#1704)",
        f"[zero-job-pending] ZERO JOBS past the threshold on a FREE concurrency group — no runner matched",
        f"[zero-job-pending] verdict=red success=0 failure=0 skipped-by-decision=0 no-verdict=1 pending=0",
        f"[zero-job-pending] NO VERDICT: a zero-job pending run has no decision — 0 failures is not a verdict",
    ]
    payload = ci_scope.check_run_payload(ci_scope.RED, head, lines,
                                         run_label=f"zero-job run {r['run']} (#1704)")
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(payload, f)
        path = f.name
    rq = run_ok(["gh", "api", f"repos/{repo}/check-runs", "--method", "POST", "--input", path])
    Path(path).unlink(missing_ok=True)
    if rq.returncode != 0:
        return f"check-run for run {r['run']} failed ({rq.returncode}): {rq.stderr.strip()}"
    return ""


def _retirement_row(r: dict) -> str:
    """One retired run as a `## Technical` bullet carrying its permanent dedupe marker (issue #6547)."""
    return (f"run {r['run']} — `{r['workflow']}` on `{r['branch']}`, head {r['head']}, created "
            f"{r['created']}: cancel answers `Cannot cancel a workflow run that is completed` "
            f"{_zombie_marker(r['run'])}")


def batch_retirement_issue(repo: str) -> dict | None:
    """The open batch retirement issue (issue #6547), or None when no batch exists yet."""
    try:
        found = json.loads(_gh(["issue", "list", "--repo", repo, "--state", "open", "--limit", "300",
                                "--search", f"\"{BATCH_MARKER}\" in:body",
                                "--json", "number,body"]) or "[]")
    except (RuntimeError, ValueError):
        return None
    return found[0] if found else None


def file_retirement_batch(repo: str, rows: list[dict]) -> tuple[str, int]:
    """Record every CONFIRMED-concluded phantom in ONE issue (issue #6547, mechanism #2600).

    The evidence is GitHub's own refusal — the cancel answers `already completed` while the run list
    row says `queued` forever. DELETE /actions/runs/{id} (GitHub's designed cleanup for runs pending
    > 24 h with no jobs) is admin-only and 403 for every identity this monitor carries, so the record
    persists in issue markers `<!-- zero-job-zombie-retired: run N -->` that every later scan reads
    (issues open OR closed) to retire a run from its findings.

    One issue per retirement CLASS, not per run: 27 single-run records filed by one scan (issue
    #6547) made the board unreadable, the exact shape issue #2600 was filed to stop. Dedupe is the
    per-run markers inside the batch body; returns `(failure reason, runs on record after the call)`.
    """
    if not rows:
        return "", 0
    batch = batch_retirement_issue(repo)
    if batch:
        body = batch.get("body") or ""
        new = [r for r in rows if _zombie_marker(r["run"]) not in body]
        if not new:
            return "", len(rows)  # every run is already on record in this batch
        updated = body.rstrip("\n") + "\n" + "\n".join(_retirement_row(r) for r in new) + "\n"
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump({"body": updated}, fh)
            path = fh.name
        rq = run_ok(["gh", "api", f"repos/{repo}/issues/{batch['number']}", "--method", "PATCH",
                     "--input", path])
        Path(path).unlink(missing_ok=True)
        if rq.returncode != 0:
            return (f"retirement batch issue {batch['number']} update failed "
                    f"({rq.returncode}): {rq.stderr.strip()}"), 0
        return "", len(new)
    text = issue_body.render(
        marker=f"<!-- {BATCH_MARKER} -->",
        problem=(
            "each confirmed-concluded phantom run was filed as its own issue: 27 open issues "
            "(#6516-#6542) one run each, all produced by a single scan of the queue. A board where "
            "every retirement is an issue cannot be read — the real defects are buried under the "
            "records."
        ),
        why=(
            "the alarm re-faces the same phantoms on every scan and can never clear (the #2584–#2588 "
            "spam, issue #2600), and the open-issue count stops meaning anything when a scan can "
            "add dozens of one-line issues to it in a pass."
        ),
        how=[
            "one issue per retirement class carries every retired run as a row in its `Technical` "
            "section, each row keeping the run's `zero-job-zombie-retired: run N` marker",
            "the batch is reused: a scan appends only the runs its body does not already record",
            "the per-run markers keep the dedupe exact — a run named in the batch is never re-filed, "
            "re-cancelled or forced RED",
        ],
        benefit=(
            "the board shows the defect, not 27 copies of it, and the monitor's memory of which "
            "runs are retired lives in one body it can read in a single search."
        ),
        acceptance=[
            "a scan that confirms N phantoms files or updates one issue, not N",
            "every run listed here carries its marker and a later scan counts it retired with no finding",
        ],
        technical=[
            "producer: scripts/check_zero_job_pending.py (file_retirement_batch + "
            "zero-job-retirement-batch marker; spec openspec/changes/zombie-retirement-batch/)",
            "measured 2026-12-08: 27 open issues titled `ci: run <id> confirmed concluded per the "
            "cancel API — zombie-retired`, one run id each",
            *[f"retired: {_retirement_row(r)}" for r in rows],
        ],
    )
    title = ("ci: confirmed-concluded phantom runs are batch-retired — one record here, "
             "one row per run")
    rq = run_ok(["gh", "issue", "create", "--repo", repo, "--title", title, "--body", text])
    if rq.returncode != 0:
        return f"retirement batch issue failed ({rq.returncode}): {rq.stderr.strip()}", 0
    return "", len(rows)


def cancel_stranded(repo: str, r: dict) -> tuple[str, str]:
    """Clear one stranded zero-job run; returns (action, reason).

    action: "cancelled" (run cancel landed), "skipped" (the jobs re-read found instantiated jobs — a
    runner finally arrived after classification, so this is not ours to kill: the #1822/#1823 class —
    reason names it), "already" (the cancel raced a conclusion: GitHub reports the run completed; the
    run is no longer live: the refusal IS the truth about these runs (issue #2600) — the caller
    retires the run with a record instead of counting it), "failed" (reason names the failure —
    delivery must stay loud, #294).

    The jobs re-read is the safety gate: classification read jobs once; a stranded verdict made at
    30 minutes must not cancel a build that got a runner at minute 31. Re-reading at the moment of
    cancelling is what keeps the #917 "never cancel a live compile" rule true across the gap.
    """
    rid = r["run"]
    try:
        jobs = json.loads(_gh(["run", "view", str(rid), "--repo", repo, "--json", "jobs"]) or "{}")
    except RuntimeError as e:
        return "failed", f"jobs re-read for run {rid} failed: {e}"
    total = len((jobs.get("jobs") if isinstance(jobs, dict) else None) or [])
    if total != 0:
        return "skipped", (f"run {rid}: {total} job(s) instantiated since classification — "
                           f"a live run is never cancelled")
    rq = run_ok(["gh", "run", "cancel", str(rid), "--repo", repo, "--force"])
    if rq.returncode != 0:
        err = (rq.stderr or "").strip()
        if "completed" in err:
            return "already", ""
        return "failed", f"run cancel for run {rid} failed ({rq.returncode}): {err}"
    return "cancelled", ""


def open_pr_head_shas(repo: str, limit: int = 100) -> dict[str, str]:
    """`head branch -> live head sha` for every OPEN pull request (issue #5055).

    This is the reference the sweep compares queued dispatches against: a dispatch is dead when the
    push that replaced its head sha is the branch's own live head. Draft PRs count — their head is
    still the only head that branch can run.
    """
    try:
        rows = json.loads(_gh(["pr", "list", "--repo", repo, "--state", "open",
                               "--limit", str(limit),
                               "--json", "headRefName,headRefOid"]) or "[]")
    except (RuntimeError, ValueError):
        return {}
    return {r["headRefName"]: r["headRefOid"] for r in rows
            if r.get("headRefName") and r.get("headRefOid")}


def queued_dispatch_rows(repo: str, workflow: str, limit: int = 100) -> list[dict]:
    """Every `pending`/`queued` row of `workflow` (by name substring), with its head sha.

    No `run view` round-trip here: the head-sha comparison needs nothing but the list row, and only
    the rows it names dead pay the jobs re-read inside `cancel_stranded`.
    """
    out: list[dict] = []
    for status in ("queued", "pending"):
        runs = json.loads(_gh(["run", "list", "--repo", repo, "--status", status,
                               "--limit", str(limit),
                               "--json", "databaseId,workflowName,headBranch,headSha,createdAt,updatedAt,url,status"])
                          or "[]")
        for run in runs:
            if workflow not in (run.get("workflowName") or ""):
                continue
            rid = run.get("databaseId")
            if rid is None:
                continue
            out.append({"run": rid,
                        "workflow": run.get("workflowName", ""),
                        "branch": run.get("headBranch", ""),
                        "head": (run.get("headSha") or "")[:12],
                        "head_sha": run.get("headSha") or "",
                        "created": run.get("createdAt", ""),
                        "url": run.get("url", "")})
    return out


def dead_head_rows(rows: list[dict], live_heads: dict[str, str]) -> list[dict]:
    """Rows whose head sha is no longer the live head of the OPEN PR that owns the branch (#5055).

    Pure, so the rule is testable without GitHub. Membership is decided by PR/branch and head sha —
    never by queue position — which is why a superseded dispatch needs no age threshold: it is dead
    the moment a push replaces its head. A row whose branch has no open PR is NOT dead here: a
    push/schedule/main dispatch has no live head to compare with, and clearing those stays the
    stranded/frozen-reaper lanes' job (#1410/#2600).
    """
    out = []
    for r in rows:
        live = live_heads.get(r.get("branch") or "")
        head = r.get("head_sha") or r.get("head") or ""
        if live and head and head != live:
            out.append(r)
    return out


def sweep_dead_heads(repo: str, workflow: str, live_heads: dict[str, str],
                     limit: int = 100) -> tuple[list[dict], int, int]:
    """Cancel every queued dispatch of `workflow` parked on a superseded head.

    Returns `(roster, queue_before, queue_after)`. The after-count is a FRESH read of the run list,
    not `before - cancelled`: GitHub keeps a phantom row in the queue list after a cancel that raced
    a conclusion (issue #2600), and arithmetic would credit the sweep with clearing depth it did not
    clear. Two reads bracket the sweep, so a clock pass carries the queue depth it found and the
    depth it left — the trend issue #5057 needs.
    """
    rows = queued_dispatch_rows(repo, workflow, limit)
    before = len(rows)
    roster = []
    for r in dead_head_rows(rows, live_heads):
        action, why = cancel_stranded(repo, r)
        roster.append(dict(r, action=action, why=why,
                           live_head=(live_heads.get(r["branch"]) or "")[:12]))
    return roster, before, len(queued_dispatch_rows(repo, workflow, limit))


def render_sweep(roster: list[dict], workflow: str, before: int, after: int) -> str:
    """The verdict line a reviewer reads: queue depth before/after, and what happened to each dispatch."""
    depth = f"queue {before} queued -> {after} queued"
    if not roster:
        return f"[{MARKER}] dead-head sweep: {workflow} {depth}; no queued dispatch is parked on a " \
               f"superseded head"
    counts: dict[str, int] = {}
    for r in roster:
        counts[r["action"]] = counts.get(r["action"], 0) + 1
    lines = [f"[{MARKER}] dead-head sweep: {workflow} {depth}; {len(roster)} queued dispatch(es) "
             f"parked on a superseded "
             f"head — {counts.get('cancelled', 0)} cancelled, "
             f"{counts.get('skipped', 0)} skipped (jobs instantiated), "
             f"{counts.get('already', 0)} already concluded, "
             f"{counts.get('failed', 0)} failed", ""]
    for r in roster:
        lines.append(f"  run {r['run']}  {r['branch']}  head {r['head']} != live {r['live_head']}  "
                     f"-> {r['action']}" + (f" ({r['why']})" if r["why"] else ""))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Flag dispatched runs pending/queued too long with zero jobs")
    ap.add_argument("--repo", required=True, help="owner/repo")
    ap.add_argument("--minutes", type=float, default=30.0, help="threshold minutes (default 30)")
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--file", action="store_true",
                    help="force every stranded run's head RED via ci-verdict and file ONE deduped "
                         "issue per stranded run (idempotent by run-id marker)")
    ap.add_argument("--cancel-stranded", action="store_true",
                    help="cancel every stranded run, INCLUDING already-filed ones (the marker dedupe "
                         "covers filing/RED only); the jobs are re-read at the moment of cancelling "
                         "and a run that instantiated jobs since classification is skipped, never "
                         "cancelled")
    ap.add_argument("--sweep-dead-heads", action="store_true",
                    help="cross-branch sweep (issue #5055): cancel every queued dispatch of "
                         "--sweep-workflow whose head sha is not the live head of the OPEN PR that "
                         "owns its branch — the residue a superseded push leaves in the producer's "
                         "concurrency group, which no trigger run will ever expire")
    ap.add_argument("--sweep-workflow", default="engine-build",
                    help="workflow name substring the dead-head sweep scans (default: engine-build)")
    args = ap.parse_args(argv)
    try:
        stats: dict = {}
        rows, zombies = zero_job_pending_runs(args.repo, minutes=args.minutes, limit=args.limit,
                                             retired=frozenset(zombie_retired_run_ids(args.repo)),
                                             stats=stats)
    except RuntimeError as e:
        print(f"[{MARKER}] github read failed: {e}", file=sys.stderr)
        return 2
    # A green run of this gate is evidence, not silence (issue #5036): the statuses read and how each
    # zero-job row was classified are printed before the verdict line, so an rc=0 can be audited
    # against the board rather than trusted.
    print(f"[{MARKER}] scanned {stats.get('scanned', 0)} run(s) across the statuses GitHub emits "
          f"(queued/pending/in_progress): {stats.get('queued_behind', 0)} zero-job row(s) "
          f"queued-behind (#1704), {stats.get('stranded', 0)} stranded (#1410), "
          f"{stats.get('retired', 0)} retired (#2600)", flush=True)
    if stats.get("zombie_holders"):
        # A green verdict must say WHY nothing was queued-behind: the siblings that looked like
        # holders had no jobs at all, so the runs behind them were stranded (issue #5889).
        print(f"[{MARKER}] {len(stats['zombie_holders'])} in_progress run(s) instantiated ZERO jobs "
            f"and were looked through as holders, not counted as queueing (#5889): "
            + ", ".join(f"run {z}" for z in sorted(stats["zombie_holders"])), flush=True)
    if zombies:
        print(f"[{MARKER}] zombie-retired {len(zombies)} run(s): retirement records on issue markers "
              f"(confirmed concluded per the cancel endpoint, issue #2600) — named, never counted: "
              + ", ".join(f"run {z['run']} ({z['workflow']})" for z in zombies), flush=True)
    print(render(rows, args.minutes))
    if args.sweep_dead_heads:
        # The cross-branch sweep (issue #5055): a trigger run can only expire dispatches queued by
        # dead heads of ITS OWN branch (PR #5056), so the residue of every other open PR stays in the
        # producer's FIFO group until GitHub retires it. This lane is the clock that clears it.
        roster, queue_before, queue_after = sweep_dead_heads(args.repo, args.sweep_workflow,
                                                             open_pr_head_shas(args.repo))
        print(render_sweep(roster, args.sweep_workflow, queue_before, queue_after), flush=True)
        sweep_failures = [r["why"] for r in roster if r["action"] == "failed"]
        if sweep_failures:
            for why in sweep_failures:
                print(f"[{MARKER}] DELIVERY FAILED: {why}", file=sys.stderr)
            return 3
    if not rows:
        return 0
    if args.file or args.cancel_stranded:
        failures: list[str] = []
        skipped: list[str] = []
        to_retire: list[dict] = []
        n_filed = n_red = 0
        n_cancelled = n_skipped = n_already = n_retired = 0
        for r in rows:
            rid = r["run"]
            # Clear first, name second: with --cancel-stranded the cancel is attempted BEFORE the
            # issue is written, so the body states the outcome that actually happened (cancelled /
            # skipped because a runner arrived / raced a conclusion / failed) rather than a promise.
            # The jobs re-read inside cancel_stranded is the safety gate — a run that instantiated
            # jobs since classification is never touched (the #1822/#1823 live-compile class).
            cancel_action: tuple[str, str] | None = None
            if args.cancel_stranded:
                cancel_action = cancel_stranded(args.repo, r)
                action, why = cancel_action
                if action == "cancelled":
                    n_cancelled += 1
                elif action == "skipped":
                    n_skipped += 1
                    skipped.append(why)
                elif action == "already":
                    n_already += 1
                else:
                    failures.append(why)
            if cancel_action and cancel_action[0] == "already":
                # GitHub's own cancel answer confirms this candidate concluded: a phantom list row,
                # not starvation (issue #2600). A retirement record is what later scans retire it
                # from — no stranded filing, no forced RED, no repeated cancel spam.
                to_retire.append(r)
                continue
            # Named once: a run already reported (its marker in an open issue) is not delivered a
            # second time — neither re-filed nor re-forced RED. A fresh stranded run gets exactly one
            # delivery: force its head RED (so the same gates that catch every other red catch this
            # one) AND file the one deduped issue naming it. The dedupe guards NAMING only: an
            # already-filed run is still a zombie today, so --cancel-stranded clears it regardless.
            if args.file and not already_filed(args.repo, rid):
                why_red = force_red_verdict(args.repo, r)
                why_file = file_one_issue(args.repo, r, render([r], args.minutes),
                                          cancel_action=cancel_action)
                n_red += 0 if why_red else 1
                n_filed += 0 if why_file else 1
                for why in (why_red, why_file):
                    if why:
                        failures.append(why)
        # One issue for the whole retirement class (issue #6547): every run the scan confirmed
        # concluded is recorded in the batch in a single call, so a scan that finds 27 phantoms
        # writes 27 rows, not 27 issues.
        if to_retire:
            why_batch, on_record = file_retirement_batch(args.repo, to_retire)
            if why_batch:
                failures.append(why_batch)
            else:
                n_retired += on_record
        if failures:
            for why in failures:
                print(f"[{MARKER}] DELIVERY FAILED: {why}", file=sys.stderr)
            return 3
        if args.file:
            print(f"[{MARKER}] filed {n_filed} deduped issue(s) and forced "
                  f"{n_red} stranded run(s) RED", flush=True)
        if args.cancel_stranded:
            print(f"[{MARKER}] cancelled {n_cancelled} stranded run(s), {n_retired} confirmed-concluded "
                  f"run(s) retired with records on file, {n_already - n_retired} confirmed-concluded "
                  f"records failed, skipped {n_skipped} (jobs instantiated since classification)",
                  flush=True)
            for why in skipped:
                print(f"[{MARKER}] cancel skipped: {why}", flush=True)
        # Confirmed phantoms do not hold the gate red once their retirement is on record: when
        # every candidate this scan confirmed concluded AND every one has a record, the findings
        # set is empty and the gate clears (issue #2600). Without --file a confirmation cannot
        # persist, so the gate stays red on purpose — the next scan would re-face the same zombies.
        if args.cancel_stranded and n_already == len(rows) and n_retired == n_already:
            return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
