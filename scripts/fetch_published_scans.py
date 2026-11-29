#!/usr/bin/env python3
"""Fetch the publish-time engine-image scan artifacts into this run's reports (issue #3157).

The engine-build lane scans every image it pushes, but a scan report left in that cell's log is
gone when the log expires. It uploads the reports as one named artifact per engine x variant cell
(`published-scan-*`) instead. This module is the read half of that handoff: it finds the most
recent successful publish runs with `gh`, downloads every `published-scan-*` artifact, and folds
them into `security-reports/` through `security_scan.collect_published_reports` — so the SAME
`security-verdict` policy and `security-issues` filing path judge them, tagged with the exact
`ref@sha256` the publish cell scanned (#3036).

No scan is weakened or skipped here: a run with no artifacts is a loud failure, not an empty
green. All commands go through `scripts/proc.py` (issue #797) and the workflow calls this module
through `make security-published-reports`.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

try:  # package-relative first, then the flat scripts/ layout CI imports it with
    from . import proc
    from . import security_scan as ss
except ImportError:
    import proc  # type: ignore
    import security_scan as ss  # type: ignore

DEFAULT_REPO = "asimov-agent/llgenie"
WORKFLOW = "engine-build.yml"
ARTIFACT_PATTERN = ss.PUBLISHED_ARTIFACT_PREFIX + "*"


def run_ids(repo: str, limit: int = 20) -> list[str]:
    """Newest-first ids of successful publish runs (a build-only run has no artifacts to fetch)."""
    url = (f"repos/{repo}/actions/workflows/{WORKFLOW}/runs"
           f"?status=success&per_page={int(limit)}")
    out = proc.run_text(["gh", "api", url, "--jq", ".workflow_runs[].id"]).strip()
    return [line.strip() for line in out.splitlines() if line.strip().isdigit()]


def download(repo: str, ids: list[str], staging: Path) -> int:
    """Download every published-scan artifact from the given runs. A run with none is not a
    failure — build-only runs and runs predating the upload step legitimately have none — but a
    `gh` command that cannot run at all propagates as an error from the proc seam."""
    staging.mkdir(parents=True, exist_ok=True)
    found = 0
    for rid in ids:
        r = proc.run_ok(["gh", "run", "download", rid, "--repo", repo,
                         "--pattern", ARTIFACT_PATTERN, "-D", str(staging)])
        if r.returncode == 0:
            found += 1
        else:
            print(f"[fetch-published] run {rid}: no {ARTIFACT_PATTERN} artifact "
                  f"({(r.stderr or '').strip()[-160:]})", file=sys.stderr)
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY") or DEFAULT_REPO)
    ap.add_argument("--staging", default=os.environ.get("PUBLISHED_STAGING") or "")
    ap.add_argument("--limit", type=int, default=20)
    args = ap.parse_args(argv)
    if not args.staging:
        raise SystemExit("usage: fetch_published_scans.py --staging <dir> [--repo owner/name] [--limit N]")
    staging = Path(args.staging)
    ids = run_ids(args.repo, args.limit)
    if not ids:
        raise SystemExit(f"[fetch-published] no successful {WORKFLOW} runs for {args.repo} — "
                         "there is no publish-time evidence to hand to the daily lane (issue #3157)")
    runs = download(args.repo, ids, staging)
    print(f"[fetch-published] {runs}/{len(ids)} run(s) carried {ARTIFACT_PATTERN} artifacts")
    return ss.collect_published_reports(staging)


if __name__ == "__main__":
    sys.exit(main())
