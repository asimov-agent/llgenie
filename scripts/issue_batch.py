"""One umbrella issue for a stream of same-kind events (issue #6549).

A reporting leg that scans GitHub and finds N occurrences of ONE condition must not file N issues. The
retirement scan did exactly that - one scan wrote 27 issues, #6516 through #6542, each naming a single
confirmed-concluded phantom run, recreating the per-event spam that issue #2600 exists to prevent. The
fix that lane landed (issue #6547, PR #6550) is general: one umbrella issue carrying one dated row per
event, with each event's own marker kept inside the umbrella body so the leg's dedupe read is unchanged.
This module is that pattern, shared, so a new leg does not re-invent it.

Dedupe contract (issue #1775): the umbrella carries a batch marker; each event keeps its own marker in
its row. A leg asks "have I already recorded this event?" by searching for the event marker - open OR
closed - so a reticketed or closed umbrella still remembers every event it ever held, and the leg never
re-files. A failed write is a finding, not a silent skip: it comes back as a reason so the caller's exit
code stays honest.

`file_batch` is the only entry point. It never reads a workflow log, never merges, and never reruns.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import issue_body  # noqa: E402  (the one issue shape, #745)


def _default_gh(args: list[str], input: str | None = None) -> str:
    """The transport a leg does not supply: plain `gh`."""
    r = subprocess.run(["gh", *args], input=input, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"gh {' '.join(args)} failed ({r.returncode}): {r.stderr.strip()}")
    return r.stdout


def _search(gh, repo: str, marker: str, state: str) -> list[dict]:
    """Issues whose body carries `marker` - a search, never a page (#2848)."""
    try:
        out = gh(["issue", "list", "--repo", repo, "--state", state,
                  "--search", f'"{marker}" in:body', "--limit", "5", "--json", "number,body"])
        return json.loads(out or "[]")
    except (RuntimeError, ValueError):
        return []


def row_line(row: dict) -> str:
    """One event line, with its own marker at the end: the row is the record AND the dedupe key."""
    return f"{row['line'].rstrip()} {row['marker']}"


def _umbrella(gh, repo: str, marker: str, allow_closed: bool = True) -> tuple[int | None, str]:
    """The umbrella issue and its body, or (None, "") when it does not exist yet.

    Both states are read by default: a closed umbrella still remembers every event it ever
    carried (#1775). A leg whose umbrella is a live work item its own PR closes (the architecture
    refresh, issue #6559) passes `allow_closed=False`: re-opening a landed work item to stack a
    second refresh onto it would attach a new PR to an issue GitHub has already resolved.
    """
    for state in ("open", "closed") if allow_closed else ("open",):
        for hit in _search(gh, repo, marker, state):
            body = gh(["api", f"repos/{repo}/issues/{hit['number']}", "--jq", ".body"])
            if marker in (body or ""):
                return hit["number"], body
    return None, ""


def umbrella_number(repo: str, marker: str, gh=None, allow_closed: bool = True) -> int | None:
    """The number of the umbrella carrying `marker`, or None."""
    number, _ = _umbrella(gh or _default_gh, repo, marker, allow_closed)
    return number


def file_batch(repo: str, *, marker: str, title: str, problem: str = "", why: str = "",
               how: list[str] | None = None, benefit: str = "", acceptance: list[str] | None = None,
               technical: list[str] | None = None, rows: list[dict],
               heading: str = "Events on record", body: str | None = None,
               gh=None) -> tuple[str, list[str]]:
    """Record every row whose marker is not already on record in the umbrella.

    `rows` is a list of `{"marker": "<per-event marker>", "line": "<one markdown row>"}`. Returns
    `(failure_reason, markers_now_on_record)`: an empty reason means every row is recorded, and the
    caller's "all confirmed" verdict is only as good as that list.
    """
    gh = gh or _default_gh
    wanted = [r for r in rows if r.get("marker")]
    if not wanted:
        return "", []
    number, existing = _umbrella(gh, repo, marker)
    if number is None:
        body = body or issue_body.render(problem=problem, why=why, how=how or [], benefit=benefit,
                                        acceptance=acceptance or [], technical=technical or [],
                                        marker=marker)
        body += f"\n\n## {heading}\n\n" + "\n".join(row_line(r) for r in wanted) + "\n"
        try:
            out = gh(["api", f"repos/{repo}/issues", "--input", "-", "--jq", ".number"],
                     input=json.dumps({"title": title, "body": body}))
        except RuntimeError as exc:
            return f"could not create the umbrella issue: {exc}", []
        if not str(out).strip().isdigit():
            return "could not create the umbrella issue: the create returned no number", []
        return "", [r["marker"] for r in wanted]
    missing = [r for r in wanted if r["marker"] not in existing]
    if not missing:
        return "", [r["marker"] for r in wanted]
    body = existing.rstrip() + "\n" + "\n".join(row_line(r) for r in missing) + "\n"
    try:
        gh(["api", "--method", "PATCH", f"repos/{repo}/issues/{number}", "--input", "-",
            "--jq", ".number"], input=json.dumps({"body": body}))
    except RuntimeError as exc:
        return f"could not append to umbrella #{number}: {exc}", []
    return "", [r["marker"] for r in wanted]
