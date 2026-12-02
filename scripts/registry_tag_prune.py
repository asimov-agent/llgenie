#!/usr/bin/env python3
"""Prune superseded GHCR versions down to the pinned set (issue #4986).

GHCR keeps every version ever pushed: 7,917 versions across the 24 container
packages measured 2026-12-02, 2,154 of them created before 2026-11-01, and the
scanner-tool images alone hold 2,315/2,330/2,310 versions each. Superseded tags
stay pullable, so old vulnerable images never stop being part of the registry
exposure.

Retention rule, per package: a version is KEPT when its tag set intersects the
currently-pinned engine image tags (resolved from the frozen params, exactly
like the publish lane), when it carries the `latest` alias, or when it is among
the newest `--tool-keep` versions of its package. Everything else is PRUNED.

Commands (driven by make, never by hand):

    make registry-tag-prune          # DRY: report keep=/delete= per package
    make registry-tag-prune GC=1     # delete the pruned versions

Exit codes: 0 = classification completed (dry or gc); 2 = the package list or a
package's versions could not be read. A GC delete failure is reported per
version and turns the run red (never a silent half-prune).

Stdlib + `gh` only: the unit suite runs this against a fake gh seam, never the
live registry.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.parse
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import engine_skills as es  # noqa: E402

DEFAULT_TOOL_KEEP = 5


def gh_json(path: str) -> object | None:
    """GET a packages-API path through gh; None when the read fails."""
    try:
        r = subprocess.run(["gh", "api", path], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return None


def gh_delete(path: str) -> bool:
    """DELETE a package version; True when the registry accepted it (204)."""
    try:
        r = subprocess.run(["gh", "api", "-X", "DELETE", path], capture_output=True,
                           text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


def pinned_tags(params_dir: Path | None = None) -> set[str]:
    """The bare tag of every currently-pinned engine image (frozen params only)."""
    tags: set[str] = set()
    for path in (params_dir or es.PARAMS_DIR).glob("*.json"):
        try:
            params = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        for variant in params.get("variants", {}):
            tag = es.image_spec(params, variant).get("tag", "")
            bare = tag.partition(":")[2]
            if bare:
                tags.add(bare)
    return tags


def version_tags(version: dict) -> set[str]:
    """The tags a published version carries (metadata.container.tags)."""
    container = (version.get("metadata") or {}).get("container") or {}
    if isinstance(container, str):
        container = json.loads(container)
    tags = container.get("tags") or []
    return {str(t) for t in tags}


def classify(versions: list[dict], pinned: set[str], tool_keep: int) -> list[tuple[dict, bool]]:
    """(version, kept) newest-first: pinned tags, `latest` alias and the newest
    `tool_keep` versions are kept; everything else is pruned."""
    ordered = sorted(versions, key=lambda v: str(v.get("created_at") or ""), reverse=True)
    out: list[tuple[dict, bool]] = []
    for i, v in enumerate(ordered):
        tags = version_tags(v)
        kept = bool(tags & pinned) or "latest" in tags or i < tool_keep
        out.append((v, kept))
    return out


def versions_of(owner: str, package: str, json_read) -> list[dict] | None:
    """All versions of a container package, paged; None when the read fails."""
    quoted = urllib.parse.quote(package, safe="")
    out: list[dict] = []
    page = 1
    while True:
        vs = json_read(f"users/{owner}/packages/container/{quoted}/versions?per_page=100&page={page}")
        if vs is None:
            return None
        if not vs:
            break
        out.extend(vs)
        if len(vs) < 100:
            break
        page += 1
    return out


def main(argv=None, *, gh_json_fn=None, gh_delete_fn=None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--repo", default="asimov-agent/llgenie", help="owner/name of the registry")
    parser.add_argument("--gc", action="store_true", help="delete pruned versions (default: dry-run report)")
    parser.add_argument("--tool-keep", type=int, default=5,
                        help="newest versions kept per scanner-tool package")
    ns = parser.parse_args(argv)
    ns.repo = ns.repo or "asimov-agent/llgenie"
    json_read = gh_json_fn or gh_json
    delete = gh_delete_fn or gh_delete
    owner = ns.repo.split("/")[0]
    listed = json_read(f"users/{owner}/packages?package_type=container")
    pkgs = [str(p["name"]) for p in listed if isinstance(p, dict) and p.get("name")] if isinstance(listed, list) else []
    if not pkgs:
        print("[registry-prune] cannot read the container package list", file=sys.stderr)
        return 2
    pinned = pinned_tags()
    total_keep = total_delete = 0
    failed = 0
    for pkg in pkgs:
        versions = versions_of(owner, pkg, json_read)
        if versions is None:
            print(f"[registry-prune] {pkg}: version list unreadable — skipped", file=sys.stderr)
            failed += 1
            continue
        cls = classify(versions, pinned, ns.tool_keep)
        keep = sum(1 for _, k in cls if k)
        pruned = [v for v, k in cls if not k]
        total_keep += keep
        total_delete += len(pruned)
        print(f"[registry-prune] {pkg}: keep={keep} delete={len(pruned)}")
        if ns.gc:
            for v in pruned:
                if not delete(f"users/{owner}/packages/container/{urllib.parse.quote(pkg, safe='')}/versions/{v['id']}"):
                    failed += 1
                    print(f"[registry-prune] {pkg}: DELETE of version {v.get('name')} failed", file=sys.stderr)
    print(f"[registry-prune] total: keep={total_keep} delete={total_delete}"
          + ("" if ns.gc else " (dry run — pass GC=1 to delete)"))
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
