#!/usr/bin/env python3
"""Report, and optionally delete, GHCR tags the committed fleet no longer names.

Why (issue #4984): a base or engine bump moves a published tag (`<pin8>-<hash8>-<variant>`
for engines, the content hash for `base-*`), and nothing retires the tag it replaced. Measured
2026-12-05, `llgenie/strata` carries 32 GHCR versions while the committed matrix names two; the
registry fills up with images no manifest can reach, and every scan/launcher listing has to wade
through them.

    make registry-tag-gc                        # report only (default)
    make registry-tag-gc GC=1                   # delete the superseded versions
    make registry-tag-gc PACKAGES=strata,agent  # restrict to named packages

Deletion is explicit, never implicit: the script refuses to run `--delete` on a tag that the
committed params, a base render, or a scanned-image manifest still names, and it prints every
version it removes. Stdlib plus `gh`, like `scripts/registry_cache_orphans.py` (its GC precedent).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PARAMS = REPO / "containers" / "engines" / "params"
SCANNED = REPO / "containers" / "scanned-images.json"
#: The registry namespace every llgenie image lives under.
NAMESPACE = "asimov-agent/llgenie"


def gh(args: list[str]) -> str:
    r = subprocess.run(["gh", "api"] + args, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"[registry-tag-gc] gh api {' '.join(args)} failed: "
                        f"{(r.stderr or r.stdout).strip()[:300]}")
    return r.stdout


def committed_tags() -> dict[str, set[str]]:
    """{package: {tags the repository can still name}, built from the committed manifests."""
    sys.path.insert(0, str(REPO / "scripts"))
    from engine_image import load_params  # noqa: PLC0415
    from engine_skills import CONTAINER_BACKENDS, base_tag, image_spec  # noqa: PLC0415

    keep: dict[str, set[str]] = {}
    for path in sorted(PARAMS.glob("*.json")):
        params = load_params(path.stem)
        pkg = f"llgenie/{params['id'].replace('.', '-')}"
        tags = keep.setdefault(pkg, set())
        for variant in params["variants"]:
            tag = image_spec(params, variant)["tag"].split(":", 1)[1]
            tags.add(tag)
            tags.add(tag + "-buildcache")
    for backend in CONTAINER_BACKENDS:
        tag = base_tag(backend).split(":", 1)[1]
        keep.setdefault(f"llgenie/base-{backend}", set()).add(tag)
        keep[f"llgenie/base-{backend}"].add(tag + "-buildcache")
    if SCANNED.is_file():
        for entry in json.loads(SCANNED.read_text(encoding="utf-8")).get("images", []):
            #: An `engine`+`variant` entry resolves through the params loop above; only a
            #: literal `ref` names a tag the GC has to know about.
            ref = entry.get("ref") if isinstance(entry, dict) else entry
            if not ref:
                continue
            #: A scanned ref is `ghcr.io/<owner>/llgenie/<package>:<tag>`, sometimes with a digest
            #: appended; the registry package name is the last two path segments.
            head, _, tag = ref.split("@", 1)[0].rpartition(":")
            if tag:
                keep.setdefault("/".join(head.split("/")[-2:]), set()).add(tag)
    #: `:latest` is an alias several lanes pull; it is never a superseded artifact.
    for tags in keep.values():
        tags.add("latest")
    return keep


def owner() -> str:
    return gh(["user", "--jq", ".login"]).strip()


def packages(user: str) -> list[str]:
    raw = gh(["user/packages?package_type=container&per_page=100", "--jq", ".[].name"])
    return [n for n in raw.splitlines() if n.startswith("llgenie/")]


def versions(user: str, package: str) -> list[dict]:
    out, page = [], 1
    while True:
        batch = json.loads(gh([f"users/{user}/packages/container/"
                               f"{package.replace('/', '%2F')}/versions?per_page=100&page={page}"]))
        out += batch
        if len(batch) < 100:
            return out
        page += 1


def candidates(versions: list[dict], allowed: set[str]) -> list[dict]:
    """The versions none of whose tags is named by the committed manifests.

    A version is kept when ANY of its tags is still reachable: `:latest` is an alias several
    lanes pull, and a `-buildcache` tag belongs to a live content hash. Pure function so the
    supersession rule is testable without touching the registry.
    """
    out = []
    for version in versions:
        tags = (version.get("metadata") or {}).get("container", {}).get("tags") or []
        if tags and not any(t in allowed for t in tags):
            out.append(version)
    return out


def report(packages_wanted: list[str], delete: bool) -> int:
    user = owner()
    keep = committed_tags()
    removed = kept = 0
    for package in packages_wanted:
        allowed = keep.get(package, set())
        if not allowed:
            print(f"[registry-tag-gc] {package}: no committed tag names this package; "
                  "refusing to touch it")
            continue
        published = versions(user, package)
        superseded = candidates(published, allowed)
        for version in superseded:
            tags = (version.get("metadata") or {}).get("container", {}).get("tags") or []
            print(f"superseded: {package}: {' '.join(tags)} (version {version['id']})")
            if delete:
                gh(["--method", "DELETE", f"user/packages/container/"
                    f"{package.replace('/', '%2F')}/versions/{version['id']}"])
                print(f"removed:    {package}: {' '.join(tags)}")
                removed += 1
        kept += len(published) - len(superseded)
    print(f"[registry-tag-gc] {removed} version(s) removed, {kept} kept "
          f"({len(packages_wanted)} package(s) inspected)"
          + ("" if delete else " — dry run: pass GC=1 to delete"))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Prune GHCR tags the committed fleet no longer names.")
    ap.add_argument("--delete", action="store_true", help="delete the superseded versions")
    ap.add_argument("--packages", default="", help="comma-separated package names to inspect")
    args = ap.parse_args(argv)

    user = owner()
    wanted = [p if "/" in p else f"llgenie/{p}" for p in args.packages.split(",") if p]
    if not wanted:
        wanted = packages(user)
    if not wanted:
        print("[registry-tag-gc] no container packages are visible to this token", file=sys.stderr)
        return 1
    return report(wanted, args.delete)


if __name__ == "__main__":
    raise SystemExit(main())
