#!/usr/bin/env python3
"""Resume the two planner sweepers when the live cron has them paused (issue #3372).

HOST-ONLY. A CI runner has no jobs.json and exits 0. The ids are the ones
`scripts/check_cron_drift.py` already versions:

  db0a3e1a3d7c  llgenie-auto-approve-merge
  71c5192ebdba  llgenie-auto-rebase-resolve

A job is paused when `enabled` is false or `state` is `paused`. Anything else,
including a fixture that omits both fields, is left alone. The resume goes
through `hermes -p llgenie-planner cron resume <id>`, which is what re-arms
the scheduler. This script does not edit jobs.json itself and does not resume
any other job.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from proc import run_live  # the ONE subprocess policy seam (issue #797)

SWEEPERS: tuple[str, ...] = ("db0a3e1a3d7c", "71c5192ebdba")


def job_is_paused(job: dict) -> bool:
    if job.get("enabled") is False:
        return True
    return str(job.get("state") or "") == "paused"


def ids_to_resume(jobs: list[dict]) -> list[str]:
    by_id = {j.get("id"): j for j in jobs if isinstance(j, dict)}
    return [job_id for job_id in SWEEPERS if job_is_paused(by_id.get(job_id) or {})]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--live", type=Path, default=Path.home() / ".hermes/profiles/llgenie-planner/cron/jobs.json")
    ap.add_argument("--hermes", default="hermes")
    args = ap.parse_args(argv)
    if not args.live.exists():
        print(f"[cron-sweepers-resume] no live {args.live} -- host-only, nothing to resume")
        return 0
    try:
        data = json.loads(args.live.read_text())
    except json.JSONDecodeError as exc:
        print(f"[cron-sweepers-resume] ERROR reading {args.live}: {exc}")
        return 2
    jobs = data.get("jobs") if isinstance(data, dict) else data
    pending = ids_to_resume(list(jobs or []))
    if not pending:
        print("[cron-sweepers-resume] ALREADY-ENABLED " + " ".join(SWEEPERS))
        return 0
    rc = 0
    for job_id in pending:
        proc = run_live(
            [args.hermes, "-p", "llgenie-planner", "cron", "resume", job_id],
            text=True,
        )
        if proc.returncode != 0:
            print(f"[cron-sweepers-resume] FAIL {job_id} exit={proc.returncode}")
            rc = proc.returncode or 1
        else:
            print(f"[cron-sweepers-resume] RESUMED {job_id}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
