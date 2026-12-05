#!/usr/bin/env python3
"""Audit acceptance ticks over closed issues and supersede the recorded-stale ones.

The #2288 follow-up (issue #2631) as a repo tool. Three legs, one file:

    audit_acceptance_ticks.py audit  --repo R --roster FILE [--quiet]
        Page every closed issue (GraphQL), collect ticked criteria citing
        `run=<id>`, read each cited run's LIVE conclusion + head, exclude
        criteria covered by a `SUPERSEDE-2288` note, report the stale count.
        Exit 0 only when zero unsuperseded stale ticks remain.
    audit_acceptance_ticks.py notes  --repo R --roster FILE --notes-dir DIR
        Render the supersession comment bodies (render_supersede_note is the
        ONLY place the note shape exists) into DIR/<issue>.md.
    audit_acceptance_ticks.py post   --repo R --roster FILE --notes-dir DIR
        Append-only, marker-idempotent posting. An issue that already carries
        `<!-- SUPERSEDE-2288 -->` is skipped. No issue body is ever edited and
        no tick is ever rewritten.

Counting method (AC2 of #2631, recorded here and printed by `audit`):
GraphQL paging over ALL closed issues (`orderBy CREATED_AT DESC`, first:100);
ticked lines matching TICK_RE; the cited run ids are those inside the criterion's
`(proven: ...)` marker per `proof_run_ids` (issue #3425) — code-quoted and
red-labelled mentions are narrative, not proof; a criterion is stale
when NONE of its cited runs is completed/success AND the issue carries no
SUPERSEDE-2288 note covering it (cover = the note quotes the criterion line);
run state from `gh api repos/<repo>/actions/runs/<id>`.

The vehicle leg (issue #5911, the retro half of the #3528 guard): the guard only
refuses a tick at write time, so criteria ticked before it landed can sit on a
closing PR whose head has a completed red check. `audit` pages the closed PRs,
maps each issue to the PRs whose body carries an adjacent `closes|fixes|resolves
#N`, reads `gh api repos/<repo>/commits/<head>/check-runs` (deduped by head),
keeps the newest attempt per check name, and counts an issue vehicle-red when a
completed check that the VERDICT JUDGES concluded failure/cancelled/timed_out — the
denominator `data/verdict-roster.json` names (issue #5913), so a red from a lane the
verdict does not judge is recorded as demoted, never as a finding. `queued`/`in_progress`
is not red; an unreadable head is reported as unreadable, never as clean.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from typing import Any

from proc import run_ok, run_checked  # noqa: E402  the subprocess policy seam (issue #797)
from verdict_roster import judged_workflows  # noqa: E402  the judged set, issue #2116/#5913

BASE_REPO = "asimov-agent/llgenie"
AUDIT_MARKER = "<!-- AUDIT-2288 -->"
SUPERSEDE_MARKER = "<!-- SUPERSEDE-2288 -->"
RED = {"failure", "cancelled", "timed_out", "startup_failure", "startup_error"}
TICK_RE = re.compile(r"^\s*- \[x\].*?run\s*=\s*(\d{6,})")
RUN_RE = re.compile(r"run\s*=\s*(\d{6,})")
PROOF_SEGMENT_RE = re.compile(r"\(proven:.*?\)")
CODE_SPAN_RE = re.compile(r"`[^`]*`")
CLOSES_ADJ = re.compile(r"(?i)\b(?:closes|fixes|resolves)\s+#(\d+)\b")
COUNTING_METHOD = (
    "GraphQL paging over all closed issues (orderBy CREATED_AT DESC, first:100); ticked lines "
    "matching ^\\s*- \\[x\\]; cited runs = run=<digits> tokens inside the (proven: ...) marker "
    "segment (the whole line when no marker exists), excluding inline-code quotes and "
    "red-labelled mentions (issue #3425); stale iff no cited run is completed/success AND no "
    "SUPERSEDE-2288 note quotes the criterion; run state (status/conclusion/head/workflow) via "
    "gh api actions/runs/<id>; per-head survey of completed/success runs via gh api "
    "actions/runs?head_sha=<head>, stored in the roster as head_green; a vehicle red is a "
    "completed failure/cancelled/timed_out check whose run's workflow is in the judged set "
    "of data/verdict-roster.json (issue #5913), resolved from the check row's run link via "
    "gh api actions/runs/<run_id>; a red from an unjudged workflow is recorded in the roster "
    "as vehicle_unjudged with its workflow name and never counts as a finding. The vehicle "
    "leg caches each head's check set in a per-head record keyed by head sha and the newest "
    "check-run id, so a later run re-queries GitHub only for heads that moved or aged past "
    "the TTL (issue #5912)."
)


def proof_run_ids(line: str) -> list[str]:
    """Run ids that are actually proof for a tick (issue #3425).

    A `run=<digits>` token counts as a cited proof only when it sits in the
    `(proven: ...)` marker segment of the criterion (legacy ticks without the
    marker fall back to the whole line). Inside that segment, a token quoted as
    inline code (the expected output of the code under test) or labelled as a red
    run ("first red run=...") is narrative, not proof.
    """
    marker = PROOF_SEGMENT_RE.search(line)
    segment = marker.group(0) if marker else line
    segment = CODE_SPAN_RE.sub("", segment)
    ids: list[str] = []
    for match in RUN_RE.finditer(segment):
        context = segment[max(0, match.start() - 12):match.start()].lower()
        if "red" in context:
            continue
        ids.append(match.group(1))
    return ids


# --------------------------------------------------------------------------- gh legs


def _gh_json(args: list[str], *, fail_ok: bool = False) -> Any:
    """One `gh api` call through the proc seam, read as JSON (concatenated
    --paginate documents are decoded one at a time)."""
    proc = run_ok(["gh", "api", *args])
    if proc.returncode != 0:
        if fail_ok:
            return None
        sys.stderr.write(f"gh api failed: {' '.join(args)}\n{proc.stderr}\n")
        raise SystemExit(1)
    text = proc.stdout.strip()
    if not text:
        return []
    docs, idx = [], 0
    while idx < len(text):
        value, idx = json.JSONDecoder().raw_decode(text, idx)
        docs.append(value)
    if len(docs) == 1:
        return docs[0]
    merged: list = []
    for doc in docs:
        merged.extend(doc if isinstance(doc, list) else [doc])
    return merged


def closed_issues(repo: str) -> list[dict]:
    """Every closed issue (number + body), newest created first — the same paging
    the #2288 audit used (UPDATED ordering times out on this corpus)."""
    items: list[dict] = []
    cursor = ""
    while True:
        query = (
            '{repository(owner:"%s",name:"%s"){'
            'issues(states:CLOSED,first:100%s,orderBy:{field:CREATED_AT,direction:DESC}){'
            ' pageInfo{hasNextPage endCursor} nodes{number body}}}}'
        ) % (repo.split("/")[0], repo.split("/")[1],
             f',after:"{cursor}"' if cursor else "")
        page = _gh_json(["graphql", "-f", f"query={query}"])["data"]["repository"]["issues"]
        items.extend(page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            return items
        cursor = page["pageInfo"]["endCursor"]
        time.sleep(0.15)


def run_states(repo: str, run_ids: list[str]) -> dict[str, tuple[str, str, str, str]]:
    states: dict[str, tuple[str, str, str, str]] = {}
    for rid in sorted(run_ids):
        out = run_ok(["gh", "api", f"repos/{repo}/actions/runs/{rid}",
                      "--jq", "[.status, .conclusion, .head_sha, .name] | @tsv"])
        line = out.stdout.strip()
        if out.returncode != 0 or not line or line == "null":
            states[rid] = ("unreadable", "", "", "")
        else:
            status, conclusion, head, name = (line.split("\t") + ["", "", ""])[:4]
            states[rid] = (status, conclusion, head, name)
        time.sleep(0.15)
    return states


def head_green(repo: str, heads: list[str]) -> dict[str, list[dict]]:
    """For each cited head: the completed/success runs GitHub lists AT that head
    (id + workflow name). The audit and the note renderer use it to say precisely
    whether the CITED workflow ever went green at the cited head — a green
    unrelated workflow at the same head does not re-prove a criterion."""
    facts: dict[str, list[dict]] = {}
    for head in sorted(heads):
        out = run_ok(["gh", "api",
                      f"repos/{repo}/actions/runs?head_sha={head}&per_page=100",
                      "--jq", '[.workflow_runs[] | select(.status == "completed" '
                              'and .conclusion == "success") | {id, name}]'])
        try:
            facts[head] = json.loads(out.stdout) if out.returncode == 0 and out.stdout.strip() else []
        except json.JSONDecodeError:
            facts[head] = []
        time.sleep(0.15)
    return facts


# ---------------------------------------------------------------- the vehicle leg (issue #5911)


def closed_prs(repo: str) -> list[dict]:
    """Every closed PR (number, body, head sha), newest created first. The vehicle
    leg needs the PR bodies because the closing relation is a `closes #N` keyword in
    the body, not a field on the issue."""
    items: list[dict] = []
    cursor = ""
    while True:
        query = (
            '{repository(owner:"%s",name:"%s"){'
            'pullRequests(states:CLOSED,first:100%s,orderBy:{field:CREATED_AT,direction:DESC}){'
            ' pageInfo{hasNextPage endCursor} nodes{number body headRefOid merged}}}}'
        ) % (repo.split("/")[0], repo.split("/")[1],
             f',after:"{cursor}"' if cursor else "")
        page = _gh_json(["graphql", "-f", f"query={query}"])["data"]["repository"]["pullRequests"]
        items.extend(page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            return items
        cursor = page["pageInfo"]["endCursor"]
        time.sleep(0.15)


def closing_prs(prs: list[dict]) -> dict[int, list[dict]]:
    """issue number -> the closed PRs whose body carries an ADJACENT close keyword.
    A bare `#N` in prose is not a claim, exactly as `check_pr_closing` requires."""
    mapping: dict[int, list[dict]] = {}
    seen: set[tuple[int, int]] = set()
    for pr in prs:
        for num in CLOSES_ADJ.findall(pr.get("body") or ""):
            key = (int(num), pr["number"])
            if key in seen:
                continue  # a body may repeat the keyword; one vehicle per PR
            seen.add(key)
            mapping.setdefault(int(num), []).append(
                {"pr": pr["number"], "head": (pr.get("headRefOid") or "")})
    return mapping


def _head_check_rows(repo: str, head: str, cache: dict[str, Any]) -> list[dict] | None:
    """The NEWEST completed attempt of every check at `head`, as raw rows: the vehicle
    leg needs the workflow that posted each row (#5913) and the newest check-run id,
    which is what the head cache keys on (#5912). `None` means the head could not be
    read — an unreadable vehicle is never treated as clean. `queued`/`in_progress`
    attempts are skipped: no verdict yet."""
    if not head:
        return None
    if head in cache:
        return cache[head]
    doc = _gh_json([f"repos/{repo}/commits/{head}/check-runs"], fail_ok=True)
    if doc is None:
        cache[head] = None
        return None
    runs = doc.get("check_runs") if isinstance(doc, dict) else doc
    newest: dict[str, dict] = {}
    for run in runs or []:
        name = run.get("name") or ""
        prev = newest.get(name)
        if prev is None or (run.get("id") or 0) > (prev.get("id") or 0):
            newest[name] = run
    out = [run for name, run in sorted(newest.items())
           if run.get("status") == "completed" and run.get("conclusion")]
    cache[head] = out
    return out


def head_checks(repo: str, head: str, cache: dict[str, Any]) -> list[list[str]] | None:
    """(check name, conclusion) for the newest completed attempt of every check at
    `head`; `None` when the head cannot be read (#5911)."""
    rows = _head_check_rows(repo, head, cache)
    if rows is None:
        return None
    return [[row.get("name") or "", row["conclusion"]] for row in rows]


#: The run a check-run row belongs to, from its Actions link (#5913).
RUN_LINK_RE = re.compile(r"/actions/runs/(\d+)")


def head_run_names(repo: str, head: str, cache: dict[str, Any]) -> dict[str, str]:
    """run id -> workflow name for the runs at `head`. An empty map means the wire
    could not be read; an unattributed red is then still a finding, never a silent
    drop (issue #5913)."""
    key = f"runs:{head}"
    if key in cache:
        return cache[key]
    doc = _gh_json([f"repos/{repo}/actions/runs?head_sha={head}"], fail_ok=True)
    runs = doc.get("workflow_runs") if isinstance(doc, dict) else doc
    mapping = {str(run.get("id")): (run.get("name") or "")
               for run in (runs or []) if isinstance(run, dict)}
    cache[key] = mapping
    return mapping


def judged_denominator() -> set[str] | None:
    """The workflow names the verdict judges (`data/verdict-roster.json`, issue
    #2116), read through `scripts/verdict_roster.py`. `None` when the roster cannot
    be read: a leg that cannot name its denominator narrows nothing."""
    try:
        names = judged_workflows(REPO_ROOT)
    except Exception:  # a missing or malformed roster must not hide a red
        return None
    return names or None


def row_workflow(row: dict, run_names: dict[str, str]) -> str | None:
    """The workflow that posted a check-run row, or None when it cannot be
    attributed (#5913)."""
    link = RUN_LINK_RE.search(row.get("html_url") or "")
    if not link:
        return None
    return run_names.get(link.group(1)) or None


#: The head cache the vehicle leg writes (issue #5912). A head is reusable when its
#: closing PR and its newest check-run id are unchanged; anything else is re-read.
#: The file lives outside the lane working tree so a cold lane reads what an earlier
#: lane measured (issue #5918).
CACHE_SCHEMA = "vehicle-cache/1"
DEFAULT_CACHE_TTL_HOURS = 72.0


def cache_root() -> str:
    """The durable root for audit artifacts (issue #5918). Overridable so a lane,
    a container or a CI runner can point it at a volume it owns."""
    return os.environ.get("LLGENIE_AUDIT_CACHE") or os.path.join(
        os.path.expanduser("~"), ".cache", "llgenie-audit")


def default_cache_path(repo: str) -> Path:
    """Repo-keyed, so two repos never share a head cache, and never inside the
    repository tree: the cache is a measurement artifact, not source (#5918)."""
    return Path(cache_root()) / repo.replace("/", "_") / "vehicle-cache.json"


def _now() -> float:
    return time.time()


def iso_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def load_vehicle_cache(path: Path | None) -> dict[str, Any]:
    """The per-head records from a previous run, or an empty cache. A missing or
    malformed file is not an error: the leg simply re-measures."""
    if not path or not path.is_file():
        return {"schema": CACHE_SCHEMA, "generated_at": "", "heads": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"schema": CACHE_SCHEMA, "generated_at": "", "heads": {}}
    if data.get("schema") != CACHE_SCHEMA:
        return {"schema": CACHE_SCHEMA, "generated_at": "", "heads": {}}
    data.setdefault("heads", {})
    return data


def save_vehicle_cache(path: Path | None, heads: dict[str, dict]) -> None:
    """Write the head records atomically (temp + replace), so a half-written cache
    never masquerades as a measurement."""
    if not path:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"schema": CACHE_SCHEMA, "generated_at": iso_now(), "heads": heads}
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    tmp.replace(path)


def cache_usable(entry: dict, pr: int, ttl_hours: float, now: float) -> bool:
    """A cached head is trusted only while it is (a) the same closing PR, (b) a head
    that actually produced a check set, and (c) inside the TTL. A moved head is a
    different key, so it is re-read by construction; an expired record is re-read
    because a re-run at the same head can change the verdict (#5912)."""
    if not entry or entry.get("pr") != pr or entry.get("checks") is None:
        return False
    measured = entry.get("measured_unix")
    if measured is None:
        return False
    return now - float(measured) <= ttl_hours * 3600.0


def head_rows_cached(repo: str, head: str, live: dict[str, Any], records: dict[str, dict],
                     pr: int, ttl_hours: float,
                     now: float) -> tuple[list[dict] | None, bool]:
    """(rows, from_cache). A fresh record for the same head and PR is returned without
    touching GitHub; anything else is measured and written back. The raw rows are what
    is stored, so a reused head still carries the workflow attribution the judged
    denominator needs (#5913). A head that cannot be read is stored as unreadable and
    never reused (#5912)."""
    entry = records.get(head)
    if entry is not None and cache_usable(entry, pr, ttl_hours, now):
        return entry["checks"], True
    rows = _head_check_rows(repo, head, live)
    records[head] = {"pr": pr,
                    "max_run_id": max((int(row.get("id") or 0) for row in rows), default=0)
                    if rows else 0,
                    "checks": rows, "measured_unix": now, "measured_at": iso_now()}
    return rows, False


def cached_vehicle_reds(roster: dict, cache_path: Path | None) -> dict[str, list]:
    """The vehicle verdicts the notes and post legs use, read from the head cache.

    Each head record carries the judged reds measured for it, so these legs take the
    verdict from the file the audit leg wrote instead of asking GitHub for the head a
    second time (issue #5919). A head the cache cannot answer yields no verdict — the
    legs never invent one — and with no cache file at all the roster's own rows are
    used, exactly as before.
    """
    records = load_vehicle_cache(cache_path)["heads"]
    verdicts: dict[str, list] = {}
    for num_str, entries in (roster.get("vehicle_red") or {}).items():
        for entry in entries:
            head = entry.get("head", "")
            record = records.get(head)
            if record is None:
                continue
            verdicts.setdefault(num_str, [])  # the cache answered this head
            if record.get("judged_reds"):
                verdicts[num_str].append(
                    {"pr": entry.get("pr"), "head": head, "checks": record["judged_reds"]})
    return verdicts


def vehicle_census(repo: str, issues: list[dict], pr_map: dict[int, list[dict]],
                   cache_path: Path | None = None,
                   ttl_hours: float = DEFAULT_CACHE_TTL_HOURS) -> dict[str, Any]:
    """Per issue with a PROOF-citing ticked criterion: the closing vehicle and the
    checks that never went green. Criteria whose `run=` tokens are narrative only
    (issue #3425) have no run to invalidate, so they stay out of the denominator.
    A red counts as a finding only when the workflow that posted it is one the
    verdict judges (`data/verdict-roster.json`, #2116) — the same denominator the
    merge gate uses (#5913). A red from a lane outside that roster is recorded in
    "unjudged" with its workflow name, never as a finding; a red whose run cannot be
    attributed stays a finding, because the leg may not narrow on a guess. Each head
    is read at most once per run and reused from `cache_path` when it is unchanged and
    inside the TTL (#5912). Returns {"red", "unjudged", "unreadable", "cache"}."""
    live: dict[str, Any] = {}
    loaded = load_vehicle_cache(cache_path)
    records = loaded["heads"]
    now = _now()
    reused = 0
    read = 0
    reused_age: list[float] = []
    judged = judged_denominator()
    red: dict[int, list[dict]] = {}
    unjudged: dict[int, list[dict]] = {}
    unreadable: dict[int, list[int]] = {}
    for issue in issues:
        if not any(TICK_RE.match(line) and proof_run_ids(line)
                   for line in (issue.get("body") or "").splitlines()):
            continue
        number = int(issue["number"])
        vehicles = pr_map.get(number)
        if not vehicles:
            continue  # closed by hand, or closed as a duplicate: no vehicle to read
        for vehicle in vehicles:
            rows, from_cache = head_rows_cached(repo, vehicle["head"], live, records,
                                               vehicle["pr"], ttl_hours, now)
            if from_cache:
                reused += 1
                reused_age.append(float(records[vehicle["head"]]["measured_unix"]))
            else:
                read += 1
            if rows is None:
                unreadable.setdefault(number, []).append(vehicle["pr"])
                continue
            run_names = head_run_names(repo, vehicle["head"], live)
            bad, off_roster = [], []
            for row in rows:
                if row["conclusion"] not in RED:
                    continue
                workflow = row_workflow(row, run_names)
                if judged is None or workflow is None or workflow in judged:
                    bad.append([row.get("name") or "", row["conclusion"]])
                else:
                    off_roster.append([row.get("name") or "", row["conclusion"], workflow])
            # The derived verdict travels with the head record, so the notes and post
            # legs can reuse it without re-reading the head (#5919).
            records[vehicle["head"]]["judged_reds"] = bad
            records[vehicle["head"]]["unjudged"] = off_roster
            if bad:
                red.setdefault(number, []).append(
                    {"pr": vehicle["pr"], "head": vehicle["head"], "checks": bad})
            if off_roster:
                unjudged.setdefault(number, []).append(
                    {"pr": vehicle["pr"], "head": vehicle["head"], "checks": off_roster})
        time.sleep(0.1)
    save_vehicle_cache(cache_path, records)
    return {"red": {str(k): v for k, v in sorted(red.items())},
            "unjudged": {str(k): v for k, v in sorted(unjudged.items())},
            "unreadable": {str(k): v for k, v in sorted(unreadable.items())},
            "cache": {"path": str(cache_path) if cache_path else None,
                      "ttl_hours": ttl_hours, "heads": len(records),
                      "reused": reused, "read": read,
                      "oldest_reused_hours": (round((now - min(reused_age)) / 3600.0, 1)
                                             if reused_age else 0.0),
                      "written_at": iso_now()}}


def issue_comments(repo: str, number: int) -> list[str]:
    docs = _gh_json([f"repos/{repo}/issues/{number}/comments", "--paginate"])
    return [c.get("body") or "" for c in docs if isinstance(c, dict)]


# ------------------------------------------------------------------- supersede notes


def render_supersede_note(issue: int,
                          entries: list[tuple[str, list[str], list[str]]],
                          run_states: dict[str, list[str]],
                          head_green: dict[str, list[dict]],
                          vehicle: list[dict] | None = None) -> str:
    """The one renderer for a supersession note (never hand-built). entries:
    (criterion_line, cited_run_ids, conclusion_labels) exactly as `audit` found
    them; `run_states`/`head_green` are the stored measurements that let each
    criterion state, per cited head, whether the CITED workflow ever went green
    at that head."""
    lines = [
        SUPERSEDE_MARKER,
        "**Supersession note (#2288 sweep, follow-up #2631, append-only — ticks stay as written).**",
        "Measured by `scripts/audit_acceptance_ticks.py` (`make audit-ticks`): each cited run below "
        "reports the conclusion shown, and the head survey under each criterion records whether the "
        "CITED workflow ever produced a completed/success run at the cited head — green runs of "
        "unrelated workflows at the same head do not re-prove these criteria. These ticks are "
        "superseded, not rewritten: the issue stays closed on its merged implementation, and "
        "acceptance going forward is governed by the #2288 machinery "
        "(`scripts/check_pr_acceptance.py`, `scripts/acceptance_writeback.py`).",
    ]
    if vehicle:
        lines.append("Closing vehicle (#5911): the PR that landed this issue had a completed "
                     "red check at its head, so these ticks are not re-proven by the vehicle.")
        for veh in vehicle:
            checks = ", ".join(f"{name} ({concl})" for name, concl in veh["checks"])
            lines.append(f"- PR #{veh['pr']} head {veh['head'][:10]}: {checks}")
    for line, run_ids, labels in entries:
        cited = ", ".join(f"run={r} ({labels[i]})" for i, r in enumerate(run_ids))
        lines.append(f"- cited: {cited}")
        lines.extend(_criterion_heads(run_ids, run_states, head_green))
        lines.append(f"> {line}")
    lines.append("")
    lines.append("Recorded stale by the AUDIT-2288 addendum; re-measure via `make audit-ticks` "
                 "(`scripts/audit_acceptance_ticks.py`).")
    return "\n".join(lines)


def _criterion_heads(run_ids: list[str], run_states: dict[str, list[str]],
                     head_green: dict[str, list[dict]]) -> list[str]:
    """One `  head <sha>: <fact>` line per distinct cited head."""
    per_head: dict[str, set[str]] = {}
    for rid in run_ids:
        st = run_states.get(rid) or ["unreadable", "", "", ""]
        head = st[2] if len(st) > 2 else ""
        if not head:
            continue
        per_head.setdefault(head, set()).add(st[3] if len(st) > 3 and st[3] else "<unknown-workflow>")
    out: list[str] = []
    for head, wfs in sorted(per_head.items()):
        greens = head_green.get(head, [])
        same = [g for g in greens if g.get("name") in wfs]
        wf_txt = "/".join(sorted(wfs))
        if same:
            fact = f"green run(s) of the cited workflow at this head: " \
                   f"{', '.join(str(g.get('id')) for g in same)}"
        elif greens:
            others = sorted({str(g.get("name", "?")) for g in greens})
            shown = ", ".join(others[:6]) + ("" if len(others) <= 6 else f" (+{len(others) - 6} more)")
            fact = (f"the cited workflow ({wf_txt}) never went green at this head; "
                    f"{len(greens)} green run(s) at the head belong to unrelated workflows: {shown}")
        else:
            fact = "no completed/success run exists at this head"
        out.append(f"  head {head[:10]}: {fact}")
    return out


def covered_criteria(comments: list[str]) -> set[str]:
    """Criterion lines covered by a SUPERSEDE-2288 note on the issue: the exact
    line the note quotes under `- cited:`."""
    covered: set[str] = set()
    for body in comments:
        if SUPERSEDE_MARKER not in body:
            continue
        quoted = False
        for line in body.splitlines():
            if line.startswith("- cited:"):
                quoted = True
            elif quoted and line.startswith("> "):
                covered.add(line[2:].strip())
            elif quoted and line.startswith("  head "):
                continue  # measured head-fact line, part of the same block
            elif quoted:
                quoted = False
    return covered


# ------------------------------------------------------------------------- audit


def collect_stale(repo: str, issues: list[dict], states: dict) -> dict[int, list[tuple[str, list[str], list[str]]]]:
    stale: dict[int, list[tuple[str, list[str], list[str]]]] = {}
    for issue in issues:
        body = issue.get("body") or ""
        for line in body.splitlines():
            if not TICK_RE.match(line):
                continue
            run_ids = proof_run_ids(line)
            if not run_ids:
                continue
            if any(states.get(r, ("unreadable", "", ""))[0] == "completed"
                   and states.get(r, ("unreadable", "", ""))[1] == "success" for r in run_ids):
                continue  # at least one green cited run -> honest tick
            stale.setdefault(int(issue["number"]), []).append((line.strip(), run_ids, []))
    return stale


def audit(repo: str, roster_path: Path, quiet: bool,
          vehicle_cache: Path | None = None,
          cache_ttl_hours: float = DEFAULT_CACHE_TTL_HOURS) -> int:
    issues = closed_issues(repo)
    ticks = [(int(i["number"]), l.strip(), proof_run_ids(l))
             for i in issues for l in (i.get("body") or "").splitlines()
             if TICK_RE.match(l) and proof_run_ids(l)]
    run_ids = sorted({r for _, _, rs in ticks for r in rs})
    states = run_states(repo, run_ids)
    stale = collect_stale(repo, issues, states)

    superseded: dict[int, list] = {}
    for num in list(stale):
        covered = covered_criteria(issue_comments(repo, num))
        keep = []
        for line, rs, _ in stale[num]:
            if line in covered:
                superseded.setdefault(num, []).append((line, rs))
            else:
                keep.append((line, rs, [states.get(r, ("unreadable", "", ""))[1] or
                                        states.get(r, ("unreadable", "", ""))[0] for r in rs]))
        if keep:
            stale[num] = keep
        else:
            del stale[num]

    # Head survey: for every head cited by a remaining stale criterion, the
    # completed/success runs GitHub lists at that head. Stored in the roster; the
    # note renderer states per criterion whether the CITED workflow ever went
    # green at its head (a green unrelated workflow never re-proves the tick).
    cited_heads = sorted({states[r][2]
                          for v in stale.values() for l, rs, _ in v for r in rs
                          if r in states and states[r][2]})
    green_at_head = head_green(repo, cited_heads)

    # The vehicle leg (#5911): a criterion can cite a green run and still sit on a
    # closing PR whose head has a completed red check. Issues whose criteria are
    # already quoted by a SUPERSEDE-2288 note drop out of the denominator.
    vehicle = vehicle_census(repo, issues, closing_prs(closed_prs(repo)),
                             cache_path=vehicle_cache, ttl_hours=cache_ttl_hours)
    bodies = {int(i["number"]): i.get("body") or "" for i in issues}
    vehicle_criteria: dict[str, list] = {}
    for num_str in list(vehicle["red"]):
        crits = [(l.strip(), proof_run_ids(l),
                  [states.get(r, ("unreadable", "", ""))[1]
                   or states.get(r, ("unreadable", "", ""))[0]
                   for r in proof_run_ids(l)])
                 for l in bodies[int(num_str)].splitlines()
                 if TICK_RE.match(l) and proof_run_ids(l)]
        vehicle_criteria[num_str] = crits
        covered = covered_criteria(issue_comments(repo, int(num_str)))
        if crits and all(c[0] in covered for c in crits):
            del vehicle["red"][num_str]

    roster = {
        "counting_method": COUNTING_METHOD,
        "measured_at": iso_now(),
        "closed_issues": len(issues),
        "ticked_criteria_citing_runs": len(ticks),
        "stale": {str(k): [[l, rs, labs] for l, rs, labs in v] for k, v in sorted(stale.items())},
        "superseded": {str(k): [[l, rs] for l, rs in v] for k, v in sorted(superseded.items())},
        "run_states": {k: list(v) for k, v in states.items()},
        "head_green": green_at_head,
        "vehicle_red": vehicle["red"],
        "vehicle_criteria": {k: v for k, v in vehicle_criteria.items() if k in vehicle["red"]},
        "vehicle_unjudged": vehicle["unjudged"],
        "vehicle_unreadable": vehicle["unreadable"],
        "vehicle_cache": vehicle["cache"],
    }
    roster_path.parent.mkdir(parents=True, exist_ok=True)
    roster_path.write_text(json.dumps(roster, indent=1), encoding="utf-8")

    n_stale = sum(len(v) for v in stale.values())
    n_super = sum(len(v) for v in superseded.values())
    n_vehicle = sum(len(v) for v in vehicle["red"].values())
    if not quiet:
        print(f"closed issues paged: {len(issues)}")
        print(f"ticked criteria citing run=<id>: {len(ticks)}")
        print(f"stale (unsuperseded) ticks: {n_stale} across {len(stale)} issues")
        print(f"superseded (SUPERSEDE-2288 covered): {n_super} across {len(superseded)} issues")
        print(f"vehicle-red closing PRs needing annotation: {n_vehicle} vehicle(s) across "
              f"{len(vehicle['red'])} issues")
        n_off = sum(len(v) for v in vehicle["unjudged"].values())
        print(f"red lanes outside the verdict roster (demoted, not findings): {n_off} "
              f"check(s) across {len(vehicle['unjudged'])} vehicle(s)")
        print(f"closing PRs whose head could not be read: {len(vehicle['unreadable'])} issue(s)")
        cache = vehicle["cache"]
        print(f"vehicle heads: {cache['reused']} reused from cache, {cache['read']} read anew "
              f"(cache {cache['path'] or 'none'} written {cache['written_at']}, "
              f"TTL {cache['ttl_hours']}h, oldest reused record "
              f"{cache['oldest_reused_hours']}h old)")
        print(f"counting method: {COUNTING_METHOD}")
        print(f"roster: {roster_path}")
    return 0 if n_stale == 0 and n_vehicle == 0 else 1


# ------------------------------------------------------------------------- notes/post


def notes(repo: str, roster_path: Path, notes_dir: Path,
          vehicle_cache: Path | None = None) -> int:
    roster = json.loads(roster_path.read_text(encoding="utf-8"))
    verdicts = cached_vehicle_reds(roster, vehicle_cache)
    notes_dir.mkdir(parents=True, exist_ok=True)
    written = 0
    for num_str in sorted(set(roster["stale"]) | set(roster.get("vehicle_red", {}))):
        entries = roster["stale"].get(num_str, []) or roster.get("vehicle_criteria", {}).get(num_str, [])
        rendered = render_supersede_note(
            int(num_str),
            [(line, rs, labs) for line, rs, labs in entries],
            roster["run_states"], roster.get("head_green", {}),
            vehicle=verdicts.get(num_str, roster.get("vehicle_red", {}).get(num_str, [])))
        (notes_dir / f"{num_str}.md").write_text(rendered, encoding="utf-8")
        written += 1
    print(f"supersession notes rendered: {written} -> {notes_dir}")
    print(f"vehicle verdicts read from the head cache: {len(verdicts)} vehicle(s) "
          f"({vehicle_cache or 'no cache given'})")
    return 0


def post(repo: str, roster_path: Path, notes_dir: Path,
         vehicle_cache: Path | None = None) -> int:
    roster = json.loads(roster_path.read_text(encoding="utf-8"))
    verdicts = cached_vehicle_reds(roster, vehicle_cache)
    posted = skipped = went_green = 0
    for num_str in sorted(set(roster["stale"]) | set(roster.get("vehicle_red", {}))):
        num = int(num_str)
        if any(SUPERSEDE_MARKER in body for body in issue_comments(repo, num)):
            skipped += 1
            continue
        if not roster["stale"].get(num_str) and num_str in verdicts and not verdicts[num_str]:
            # The head cache says the closing vehicle is green: there is nothing to
            # supersede, and the leg learned that from the cache, not from GitHub.
            went_green += 1
            continue
        body = (notes_dir / f"{num_str}.md").read_text(encoding="utf-8")
        # The payload travels as a file, not piped stdin: main's `run_checked` still
        # absorbs unknown kwargs, and forwarding `input` is PR #2633's lane, not this one.
        payload = notes_dir / "post-payload.json"
        payload.write_text(json.dumps({"body": body}), encoding="utf-8")
        run_checked(
            ["gh", "api", "-X", "POST", f"repos/{repo}/issues/{num}/comments",
             "--input", str(payload)],
        )
        posted += 1
        time.sleep(0.2)
    print(f"supersession notes posted: {posted}; skipped (marker already on the issue): "
          f"{skipped}; skipped (the head cache reports the vehicle green): {went_green}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="audit_acceptance_ticks", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    def _common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--repo", default=BASE_REPO)

    a = sub.add_parser("audit", help="re-measure the tick corpus; exit 0 only when no unsuperseded stale tick remains")
    _common(a)
    a.add_argument("--roster", required=True)
    a.add_argument("--quiet", action="store_true")
    a.add_argument("--vehicle-cache", default=None,
                   help="per-head check cache the vehicle leg reads/writes (issue #5912); "
                        "defaults to the durable repo-keyed path (issue #5918)")
    a.add_argument("--cache-ttl-hours", type=float, default=DEFAULT_CACHE_TTL_HOURS,
                   help="how long a cached head may be trusted before it is re-read")
    n = sub.add_parser("notes", help="render supersession comment bodies from the roster")
    _common(n)
    n.add_argument("--roster", required=True)
    n.add_argument("--notes-dir", required=True)
    n.add_argument("--vehicle-cache", default=None,
                   help="the per-head cache the audit leg wrote; the vehicle verdicts "
                        "are read from it instead of re-fetched (issue #5919)")
    p = sub.add_parser("post", help="append-only idempotent posting of the rendered notes")
    _common(p)
    p.add_argument("--roster", required=True)
    p.add_argument("--notes-dir", required=True)
    p.add_argument("--vehicle-cache", default=None,
                   help="the per-head cache the audit leg wrote; head verdicts come from "
                        "it, never from a second GitHub read (issue #5919)")

    args = ap.parse_args(argv)
    if args.cmd == "audit":
        cache = Path(args.vehicle_cache) if args.vehicle_cache else default_cache_path(args.repo)
        return audit(args.repo, Path(args.roster), args.quiet,
                     vehicle_cache=cache,
                     cache_ttl_hours=args.cache_ttl_hours)
    if args.cmd == "notes":
        return notes(args.repo, Path(args.roster), Path(args.notes_dir),
                     vehicle_cache=Path(args.vehicle_cache) if args.vehicle_cache else None)
    return post(args.repo, Path(args.roster), Path(args.notes_dir),
                vehicle_cache=Path(args.vehicle_cache) if args.vehicle_cache else None)


if __name__ == "__main__":
    raise SystemExit(main())
