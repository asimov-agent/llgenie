#!/usr/bin/env python3
"""Fetch the publish-time engine-image scan artifacts into this run's reports (issue #3157).

The engine-build lane scans every image it pushes, but a scan report left in that cell's log is
gone when the log expires. It uploads the reports as one named artifact per engine x variant cell
(`published-scan-*`) instead. This module is the read half of that handoff: it walks the successful
publish runs newest-first, downloads every `published-scan-*` artifact, and folds them into
`security-reports/` through `security_scan.collect_published_reports` — so the SAME
`security-verdict` policy and `security-issues` filing path judge them, tagged with the exact
`ref@sha256` the publish cell scanned (#3036).

Two measured defects in the old walk (issue #5064), both read from run 47028079534's log:

- it read only the newest 20 publish runs, so a cell whose last publish was older looked unscanned;
- it unpacked every artifact of a run into ONE staging directory, so two artifacts carrying the same
  filename collided — `error extracting "published-scan-ollama-cpu.meta.json": openat
  published-scan-ollama-cpu.meta.json: file exists` — and the `gh` non-zero exit was printed as
  "no published-scan-* artifact", i.e. a download failure was reported as a missing scan.

So each artifact now lands in a directory named for itself, the walk stops as soon as every
published cell has a report, and a download failure is named as a download failure. No scan is
weakened or skipped: a run with no artifacts is a loud note, never an empty green. All commands go
through `scripts/proc.py` (issue #797) and the workflow calls this module through
`make security-published-reports`.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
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
PAGE = 100  # the runs/artifacts endpoints cap at 100 per page
MAX_PAGES = 10
RETENTION_DAYS = 30  # actions/upload-artifact retention-days in engine-build.yml: older artifacts are gone
DEFAULT_LIMIT = 500  # the walk stops early or at the retention boundary; the limit is only a ceiling


def gh_json(path: str, jq: str) -> list[str]:
    """The lines `gh api <path> --jq <jq>` prints. A failed call yields nothing, loudly."""
    r = proc.run_ok(["gh", "api", path, "--jq", jq])
    if r.returncode != 0:
        print(f"[fetch-published] gh api {path} failed (rc={r.returncode}): "
              f"{(r.stderr or r.stdout).strip()[-160:]}", file=sys.stderr)
        return []
    return [line.strip() for line in (r.stdout or "").splitlines() if line.strip()]


def run_ids(repo: str, limit: int = DEFAULT_LIMIT) -> list[str]:
    """Newest-first ids of successful publish runs, paged past the first page (issue #5064).

    The walk is bounded by the artifact RETENTION_DAYS, not by a run count: an artifact older than
    the retention window no longer exists to download, so paging past it buys nothing, while a
    cell whose last publish is inside the window but beyond the newest 60 runs was simply never
    reached (issue #5866). A build-only run has no artifacts to fetch.
    """
    ids: list[str] = []
    cutoff = datetime.now(timezone.utc) - timedelta(days=RETENTION_DAYS)
    for page in range(1, MAX_PAGES + 1):
        rows = gh_json(f"repos/{repo}/actions/workflows/{WORKFLOW}/runs"
                       f"?status=success&per_page={PAGE}&page={page}",
                       ".workflow_runs[] | [.id, .created_at] | join(\" \")")
        if not rows:
            break
        stale = False
        for row in rows:
            run_id, _, created = row.partition(" ")
            if not run_id:
                continue
            try:
                if datetime.fromisoformat(created.replace("Z", "+00:00")) < cutoff:
                    stale = True
            except ValueError:
                pass
            ids.append(run_id)
        if stale:
            break
        if len(ids) >= limit:
            break
    return ids[:limit]


def artifact_names(repo: str, run_id: str) -> list[str]:
    """The `published-scan-*` artifact names a run uploaded — possibly none."""
    return [name for name in gh_json(f"repos/{repo}/actions/runs/{run_id}/artifacts"
                                     f"?per_page={PAGE}", ".artifacts[].name")
            if name.startswith(ss.PUBLISHED_ARTIFACT_PREFIX)]


def download_artifact(repo: str, run_id: str, name: str, dest: Path) -> bool:
    """Extract ONE artifact into a directory that belongs to that artifact alone.

    One artifact per directory is the collision guard (issue #5064): `gh run download <run>
    --pattern published-scan-*` unpacks every matching artifact of a run into the same folder, so
    two cells whose reports share a filename fail to extract. A non-zero exit is reported as a
    download failure, never as a missing artifact.
    """
    dest.mkdir(parents=True, exist_ok=True)
    r = proc.run_ok(["gh", "run", "download", run_id, "--repo", repo,
                     "--pattern", name, "-D", str(dest)])
    if r.returncode == 0:
        return True
    print(f"[fetch-published] run {run_id}: downloading artifact {name} FAILED "
          f"(rc={r.returncode}): {(r.stderr or r.stdout).strip()[-160:]} (issue #5064)",
          file=sys.stderr)
    return False


def folded_cells(staging: Path) -> set[tuple[str, str]]:
    """Cells already present in the staging dir, read from their meta files (issue #5064)."""
    cells: set[tuple[str, str]] = set()
    for meta in staging.rglob(f"{ss.PUBLISHED_ARTIFACT_PREFIX}*.meta.json"):
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        engine, variant = str(data.get("engine") or ""), str(data.get("variant") or "")
        if engine and variant:
            cells.add((engine, variant))
    return cells


def fetch(repo: str, ids: list[str], staging: Path) -> int:
    """Walk publish runs newest-first until every published cell has a report (issue #5064).

    Returns the number of artifacts downloaded. A run that legitimately uploaded none (a build-only
    run, or one predating the upload step) is noted, not failed; a download that fails is counted as
    a failure and named.
    """
    staging.mkdir(parents=True, exist_ok=True)
    wanted = set(ss.published_cells())
    downloaded = 0
    walked = 0
    seen: set[str] = set()
    for run_id in ids:
        walked += 1
        names = artifact_names(repo, run_id)
        if not names:
            print(f"[fetch-published] run {run_id} uploaded no {ARTIFACT_PATTERN} artifact")
            continue
        for name in names:
            if name in seen:
                continue
            if download_artifact(repo, run_id, name, staging / name):
                seen.add(name)
                downloaded += 1
            else:
                # The artifact EXISTS — the download is what failed (issue #5064). Saying "no
                # published-scan-* artifact" here sent the lane chasing a scan that was never missing.
                print(f"[fetch-published] run {run_id}: {name} exists but its download FAILED "
                      f"(issue #5064) — not a missing report", file=sys.stderr)
        have = folded_cells(staging)
        if wanted <= have:
            print(f"[fetch-published] coverage complete after {walked} run(s): "
                  f"{len(have)}/{len(wanted)} published cells have a report (issue #5064)")
            break
    else:
        missing = sorted(wanted - folded_cells(staging))
        print(f"[fetch-published] walked {walked} run(s); "
              f"{len(wanted) - len(missing)}/{len(wanted)} published cells have a report")
        for engine, variant in missing:
            print(f"  MISSING: {engine}/{variant}")
    return downloaded


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY") or DEFAULT_REPO)
    ap.add_argument("--staging", default=os.environ.get("PUBLISHED_STAGING") or "")
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    args = ap.parse_args(argv)
    if not args.staging:
        raise SystemExit("usage: fetch_published_scans.py --staging <dir> [--repo owner/name] [--limit N]")
    staging = Path(args.staging)
    ids = run_ids(args.repo, args.limit)
    if not ids:
        raise SystemExit(f"[fetch-published] no successful {WORKFLOW} runs for {args.repo} — "
                         "there is no publish-time evidence to hand to the daily lane (issue #3157)")
    fetched = fetch(args.repo, ids, staging)
    print(f"[fetch-published] {fetched} published-scan artifact(s) downloaded from "
          f"{len(ids)} candidate run(s), one per directory (issue #5064)")
    return ss.collect_published_reports(staging)


if __name__ == "__main__":
    sys.exit(main())
