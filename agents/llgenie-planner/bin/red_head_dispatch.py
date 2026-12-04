#!/usr/bin/env python3
"""One kanban card per concluded per-PR red. Dry-run unless --apply.

check-pr-acceptance, check-pr-acceptance-body, check-pr-commit-checkboxes, and
check-pr-closing each get their own card. The same make target is not one
shared card. A card whose title names only merged ``PR #N`` numbers is
completed with the merge sha. Tokens are never printed.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = "asimov-agent/llgenie"
HERMES = Path.home() / ".hermes/hermes-agent/.hermes/bin/hermes"

# Longest name first so check-pr-acceptance-body is not check-pr-acceptance.
PER_PR_CHECKS = (
    "check-pr-acceptance-body",
    "check-pr-commit-checkboxes",
    "check-pr-acceptance",
    "check-pr-closing",
)
ASSIGNEES = {
    "check-pr-acceptance": "llgenie-pr-reviever",
    "check-pr-acceptance-body": "llgenie-pr-reviever",
    "check-pr-commit-checkboxes": "llgenie-ci-pipelines-maintainer",
    "check-pr-closing": "llgenie-ci-pipelines-maintainer",
}
RED_CONCLUSIONS = {"failure", "timed_out", "startup_failure"}
IN_FLIGHT = {"queued", "in_progress", "pending", "waiting", "requested"}
PR_REF = re.compile(r"PR #(\d+)")
_SECRET = re.compile(r"gho_[A-Za-z0-9]+|github_pat_[A-Za-z0-9_]+|ghp_[A-Za-z0-9]+")


def redact(text: str) -> str:
    return _SECRET.sub("[redacted]", text or "")


def match_step(name: str) -> str | None:
    """Return the per-PR check named by a failed step, longest name first."""
    text = name or ""
    for check in PER_PR_CHECKS:
        if check in text:
            return check
    return None


def checks_from_steps(names: list[str]) -> list[tuple[str, str]]:
    """One (check, step name) pair per check, in first-seen order."""
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for name in names:
        check = match_step(name)
        if check and check not in seen:
            seen.add(check)
            found.append((check, name))
    return found


def plan(rows: list[dict]) -> list[dict]:
    """One action per (pull request, per-PR check). Never one action for the set."""
    actions: list[dict] = []
    for row in rows:
        for check, step in row.get("steps") or []:
            actions.append({
                "number": int(row["number"]),
                "sha": row.get("sha") or "",
                "check": check,
                "step": step,
                "run_id": row.get("run_id"),
                "branch": row.get("branch") or "",
                "head_repo": row.get("head_repo") or REPO,
                "assignee": ASSIGNEES[check],
            })
    return actions


# complete refuses these. A cancelled card for a merged pull request is already terminal.
TERMINAL = {"done", "cancelled", "archived"}


def stale_merged(cards: list[dict], merged_numbers: set[int]) -> list[dict]:
    """Cards whose every ``PR #N`` is merged, and that name at least one.

    A title that also names an open pull request is left alone. Done, cancelled,
    and archived cards are left alone. A title with no ``PR #N`` is left alone.
    """
    out: list[dict] = []
    for card in cards:
        if (card.get("status") or "") in TERMINAL:
            continue
        nums = [int(n) for n in PR_REF.findall(card.get("title") or "")]
        if nums and all(n in merged_numbers for n in nums):
            out.append(card)
    return out


def _title_has(title: str, number: int, check: str) -> bool:
    text = title or ""
    if "red-head" not in text:
        return False
    if re.search(rf"(?<!\d)#{number}(?!\d)", text) is None:
        return False
    return re.search(rf"(?<![A-Za-z0-9-]){re.escape(check)}(?![A-Za-z0-9-])", text) is not None


def hold_decision(cards: list[dict], number: int, sha: str, check: str) -> tuple[str, str]:
    """``skip`` when a non-done red-head card already names this pull request and check.

    When the only matches are done, the key gains ``-r<count>`` so a finished
    card that left the head red is not a permanent skip.
    """
    matches = [c for c in cards if _title_has(c.get("title") or "", number, check)]
    live = [c for c in matches if (c.get("status") or "") not in {"done", "archived"}]
    if live:
        return ("skip", str(live[0].get("id") or ""))
    done = sum(1 for c in matches if (c.get("status") or "") == "done")
    key = f"red-head-{number}-{(sha or '')[:12]}-{check}"
    if done:
        key = f"{key}-r{done}"
    return ("create", key)


def red_runs(runs: list[dict]) -> list[dict]:
    """Newest completed red run per workflow. An in-flight newest run is not a red."""
    grouped: dict[str, list[dict]] = {}
    for run in runs:
        grouped.setdefault(run.get("workflowName") or "", []).append(run)
    chosen: list[dict] = []
    for group in grouped.values():
        group.sort(key=lambda row: row.get("createdAt") or "", reverse=True)
        newest = group[0]
        if (newest.get("status") or "").lower() in IN_FLIGHT:
            continue
        if (newest.get("conclusion") or "").lower() in RED_CONCLUSIONS:
            chosen.append(newest)
    return chosen


def failed_step_names(payload: dict) -> list[str]:
    names: list[str] = []
    for job in payload.get("jobs") or []:
        if (job.get("conclusion") or "").lower() != "failure":
            continue
        for step in job.get("steps") or []:
            if (step.get("conclusion") or "").lower() == "failure":
                names.append(step.get("name") or "")
    return names


def render_brief(action: dict, agents_line: str) -> str:
    number = action["number"]
    check = action["check"]
    sha = action.get("sha") or ""
    branch = action.get("branch") or ""
    head_repo = action.get("head_repo") or REPO
    assignee = action["assignee"]
    step = action.get("step") or check
    run_id = action.get("run_id") or ""
    return (
        f"red-head PR #{number} {check} at {sha}\n"
        f"\n"
        f"AGENTS: {agents_line}\n"
        f"$HOME is the home directory. Do not hard-code a user path.\n"
        f"\n"
        f"Branch: {branch} on {head_repo}. This pull request already exists.\n"
        f"Fix {check} on that branch. If the branch does not contain origin/main,\n"
        f"rebase onto origin/main first. Push with plain --force-with-lease to the\n"
        f"pull request head repository ({head_repo}). Do not open a second pull request.\n"
        f"Do not push main. Do not tick a box unless the tick names run=<id>.\n"
        f"Workspace is scratch. Do not pass --workspace worktree --branch for this\n"
        f"existing branch.\n"
        f"\n"
        f"Failing step: {step}\n"
        f"Run: {run_id}\n"
        f"Head: {sha}\n"
        f"\n"
        f"BOT {assignee} · working on PR #{number} · branch {branch} · "
        f"blocked on {check} · next push the repaired head\n"
    )


def _run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, capture_output=True, text=True)  # proc-allow: returncode checked by the caller; stderr is redacted before any print


def _gh_json(args: list[str]):
    proc = _run(["gh", *args])
    if proc.returncode != 0:
        raise RuntimeError(redact((proc.stderr or proc.stdout or "gh failed").strip())[:400])
    return json.loads(proc.stdout or "null")


def _hermes(args: list[str]) -> subprocess.CompletedProcess[str]:
    return _run([str(HERMES), *args])


def _agents_line(repo: Path) -> str:
    show = _run(["git", "-C", str(repo), "show", "origin/main:AGENTS.md"])  # proc-allow: returncode checked on the next line; output is the agents file, not a token
    if show.returncode != 0:
        return "unmeasured"
    text = show.stdout or ""
    sha = _run(["git", "-C", str(repo), "rev-parse", "origin/main"])  # proc-allow: returncode checked below; prints a sha only
    digest = (sha.stdout or "").strip()
    if sha.returncode != 0 or not digest:
        return "unmeasured"
    lines = text.count("\n") + (0 if text.endswith("\n") or not text else 1)
    return f"{digest} {len(text.encode())}b {lines}l"


def _open_prs() -> list[dict]:
    rows = _gh_json([
        "pr", "list", "--repo", REPO, "--state", "open", "--limit", "100",
        "--json", "number,headRefOid,headRefName,headRepositoryOwner,baseRefName",
    ])
    out = []
    for row in rows or []:
        owner = ((row.get("headRepositoryOwner") or {}) or {}).get("login") or "asimov-agent"
        out.append({
            "number": int(row["number"]),
            "sha": row.get("headRefOid") or "",
            "branch": row.get("headRefName") or "",
            "head_repo": f"{owner}/llgenie",
            "base": row.get("baseRefName") or "",
        })
    return out


def _runs_for(sha: str) -> list[dict]:
    if not sha:
        return []
    return _gh_json([
        "run", "list", "--repo", REPO, "--commit", sha, "--limit", "30",
        "--json", "databaseId,status,conclusion,workflowName,createdAt,headSha",
    ]) or []


def _cards() -> list[dict]:
    proc = _hermes(["kanban", "list", "--json"])
    if proc.returncode != 0:
        raise RuntimeError(redact((proc.stderr or proc.stdout or "kanban list failed").strip())[:400])
    data = json.loads(proc.stdout or "[]")
    if isinstance(data, dict):
        data = data.get("tasks") or data.get("cards") or []
    return list(data or [])


def _merged_numbers(cards: list[dict], open_numbers: set[int]) -> dict[int, str]:
    wanted: set[int] = set()
    for card in cards:
        if (card.get("status") or "") == "done":
            continue
        wanted.update(int(n) for n in PR_REF.findall(card.get("title") or ""))
    merged: dict[int, str] = {}
    for number in sorted(wanted - open_numbers):
        try:
            view = _gh_json([
                "pr", "view", str(number), "--repo", REPO,
                "--json", "state,mergeCommit",
            ])
        except RuntimeError:
            continue
        if (view.get("state") or "").upper() == "MERGED":
            commit = view.get("mergeCommit") or {}
            merged[number] = (commit.get("oid") or commit.get("sha") or "")
    return merged


def _create(action: dict, key: str, agents_line: str) -> str:
    title = f"red-head PR #{action['number']} {action['check']}"
    body = render_brief(action, agents_line)
    with tempfile.NamedTemporaryFile("w", prefix="red-head-", suffix=".md", delete=False) as handle:
        handle.write(body)
        path = handle.name
    try:
        proc = _hermes([
            "kanban", "create", title,
            "--body-file", path,
            "--assignee", action["assignee"],
            "--workspace", "scratch",
            "--max-runtime", "5400",
            "--created-by", "llgenie-planner",
            "--idempotency-key", key,
        ])
    finally:
        Path(path).unlink(missing_ok=True)
    text = redact(proc.stdout or "") + redact(proc.stderr or "")
    if proc.returncode != 0:
        raise RuntimeError(text[:400] or "kanban create failed")
    match = re.search(r"t_[a-z0-9]+", text)
    if not match:
        raise RuntimeError("kanban create returned no task id")
    return match.group(0)


def _complete(card: dict, merge_sha: str) -> None:
    result = f"pull request merged at {merge_sha or 'unknown'}"
    proc = _hermes([
        "kanban", "complete", str(card.get("id")),
        "--result", result,
        "--force",
    ])
    if proc.returncode != 0:
        raise RuntimeError(redact((proc.stderr or proc.stdout or "complete failed").strip())[:400])


def build_rows(prs: list[dict], runs_of, jobs_of) -> list[dict]:
    rows = []
    for pr in prs:
        try:
            runs = red_runs(runs_of(pr["sha"]))
        except RuntimeError as exc:
            print(f"PR #{pr['number']} runs-error {exc}")
            continue
        steps: list[tuple[str, str]] = []
        run_ids: list[str] = []
        seen: set[str] = set()
        for run in runs:
            run_id = str(run.get("databaseId") or "")
            try:
                payload = jobs_of(run_id)
            except RuntimeError as exc:
                print(f"PR #{pr['number']} jobs-error run={run_id} {exc}")
                continue
            for check, step in checks_from_steps(failed_step_names(payload)):
                if check not in seen:
                    seen.add(check)
                    steps.append((check, step))
                    run_ids.append(run_id)
        if not steps:
            continue
        rows.append({
            "number": pr["number"],
            "sha": pr["sha"],
            "branch": pr["branch"],
            "head_repo": pr["head_repo"],
            "steps": steps,
            "run_id": run_ids[0] if run_ids else "",
        })
    return rows


def format_report(per_pr: int, created: int, skipped: int, completed: int, lines: list[str], apply: bool) -> str:
    mode = "apply" if apply else "dry-run"
    head = f"mode={mode} per-pr={per_pr} created={created} skipped={skipped} completed-merged={completed}"
    return "\n".join([head, *lines])


def execute(apply: bool, repo: Path) -> int:
    prs = _open_prs()
    open_numbers = {pr["number"] for pr in prs}

    def runs_of(sha: str) -> list[dict]:
        return _runs_for(sha)

    def jobs_of(run_id: str) -> dict:
        return _gh_json(["run", "view", run_id, "--repo", REPO, "--json", "jobs"])

    rows = build_rows(prs, runs_of, jobs_of)
    actions = plan(rows)
    cards = _cards() if HERMES.is_file() else []
    merged = _merged_numbers(cards, open_numbers) if cards else {}
    finishing = stale_merged(cards, set(merged))
    agents_line = _agents_line(repo)
    created = 0
    skipped = 0
    completed = 0
    lines: list[str] = []
    known = {str(card.get("id")) for card in cards}
    for card in finishing:
        nums = [int(n) for n in PR_REF.findall(card.get("title") or "")]
        sha = merged.get(nums[0], "") if nums else ""
        if apply:
            try:
                _complete(card, sha)
            except RuntimeError as exc:
                lines.append(f"complete-error {card.get('id')} {exc}")
                continue
        lines.append(f"complete {card.get('id')} PR #{nums[0] if nums else '?'} merge={sha}")
        completed += 1
    for action in actions:
        decision, key = hold_decision(cards, action["number"], action["sha"], action["check"])
        if decision == "skip":
            skipped += 1
            lines.append(
                f"PR #{action['number']} {action['check']} assignee={action['assignee']} "
                f"action=skip card={key}"
            )
            continue
        lines.append(
            f"PR #{action['number']} {action['check']} assignee={action['assignee']} "
            f"action=create key={key} sha={action['sha'][:12]}"
        )
        if not apply:
            created += 1
            continue
        task_id = _create(action, key, agents_line)
        if task_id in known:
            skipped += 1
            created -= 0
            lines[-1] = (
                f"PR #{action['number']} {action['check']} assignee={action['assignee']} "
                f"action=skip card={task_id}"
            )
        else:
            created += 1
            known.add(task_id)
            cards.append({
                "id": task_id,
                "title": f"red-head PR #{action['number']} {action['check']}",
                "status": "ready",
            })
    if apply:
        proc = _hermes(["kanban", "dispatch"])
        detail = redact((proc.stdout or proc.stderr or "").strip().splitlines()[0] if (proc.stdout or proc.stderr) else "")
        lines.append(f"dispatch rc={proc.returncode} {detail[:180]}")
    print(format_report(len(actions), created, skipped, completed, lines, apply))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dispatch one card per per-PR red")
    parser.add_argument("--apply", action="store_true", help="create cards and dispatch once")
    parser.add_argument("--repo", default=os.environ.get("LLGENIE_REPO", str(Path.home() / "repository/git/llgenie")))
    args = parser.parse_args(argv)
    try:
        return execute(args.apply, Path(args.repo))
    except RuntimeError as exc:
        print(f"red-head-dispatch: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
