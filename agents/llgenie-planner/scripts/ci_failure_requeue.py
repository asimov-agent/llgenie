#!/usr/bin/env python3
"""Return auto-blocked pipeline cards to the owning lane.

A Hermes runtime kill (``elapsed Ns > limit Ns``) or a managed-worker exit
sets ``status=blocked``. That is not a human stop. A card whose title
contains ``red-head`` or ``check-pr-`` goes back to ready so the same
assignee keeps fixing the failed main pipeline or that pull request's
failed checks.

A READ-ONLY MIRROR and the owner-only required_status_checks card stay
blocked. A blocked card with neither title token stays blocked, including
a docs card killed at the same runtime limit. ``needs_input`` with no
runtime error stays blocked.

Dry-run unless ``--apply``. ``--apply`` calls ``hermes kanban unblock``.
"""

from __future__ import annotations

import os
import re
import sqlite3
import subprocess
import sys

DB = os.environ.get("KANBAN_DB", os.path.expanduser("~/.hermes/kanban.db"))
HERMES_BIN = os.environ.get(
    "HERMES_BIN",
    os.path.expanduser("~/.hermes/hermes-agent/.hermes/bin/hermes"),
)
APPLY = "--apply" in sys.argv[1:]

RUNTIME_ERROR = re.compile(r"elapsed \d+s > limit \d+s|managed_worker_failed")
PIPELINE_TITLE = re.compile(r"red-head|check-pr-")
HOLD = re.compile(r"READ-ONLY MIRROR|owner-only required_status_checks", re.IGNORECASE)


def pipeline_title(title: str) -> bool:
    """True when this title is a failed-pipeline card the lane still owns."""
    text = title or ""
    if HOLD.search(text):
        return False
    return PIPELINE_TITLE.search(text) is not None


def selectable(title: str, error: str | None, status: str = "blocked") -> bool:
    """True when a blocked card was parked by a runtime kill or a dead worker."""
    if status != "blocked":
        return False
    if not pipeline_title(title):
        return False
    return RUNTIME_ERROR.search(error or "") is not None


def load_blocked(db_path: str) -> list[dict]:
    con = sqlite3.connect(db_path)
    try:
        rows = con.execute(
            "SELECT id, title, COALESCE(last_failure_error, ''), status "
            "FROM tasks WHERE status = 'blocked'"
        ).fetchall()
    finally:
        con.close()
    return [
        {"id": row[0], "title": row[1] or "", "error": row[2] or "", "status": row[3]}
        for row in rows
    ]


def plan(rows: list[dict]) -> list[dict]:
    return [row for row in rows if selectable(row["title"], row.get("error"), row.get("status", "blocked"))]


def unblock(task_id: str, hermes_bin: str = HERMES_BIN) -> bool:
    reason = (
        "runtime or worker failure on a red-head/check-pr card; "
        "the owning lane keeps the failed pipeline"
    )
    try:
        return subprocess.call(  # proc-allow: hermes kanban unblock is the orchestrator verb; rc is the result
            [hermes_bin, "kanban", "unblock", task_id, "--reason", reason],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ) == 0
    except OSError:
        return False


def run(apply: bool = APPLY, db_path: str = DB, hermes_bin: str = HERMES_BIN) -> int:
    if not os.path.exists(db_path):
        print(f"[ci-failure-requeue] no kanban DB at {db_path}")
        print("[ci-failure-requeue] requeued=0 selected=0 held=0 mode=DRY")
        return 0
    rows = load_blocked(db_path)
    chosen = plan(rows)
    requeued = 0
    for row in chosen:
        if not apply:
            print(f"[ci-failure-requeue] WOULD unblock {row['id']} {row['title'][:80]}")
            continue
        if unblock(row["id"], hermes_bin):
            print(f"[ci-failure-requeue] unblocked {row['id']}")
            requeued += 1
        else:
            print(f"[ci-failure-requeue] WARN unblock failed {row['id']}")
    held = len(rows) - len(chosen)
    mode = "APPLY" if apply else "DRY"
    print(f"[ci-failure-requeue] requeued={requeued if apply else 0} selected={len(chosen)} held={held} mode={mode}")
    return 0


if __name__ == "__main__":
    sys.exit(run())
