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
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PARAMS = REPO / "containers" / "engines" / "params"
SCANNED = REPO / "containers" / "scanned-images.json"
#: The registry namespace every llgenie image lives under.
NAMESPACE = "asimov-agent/llgenie"

sys.path.insert(0, str(REPO / "scripts"))
from proc import run_ok  # noqa: E402  # the ONE subprocess policy seam (issue #797)


def gh(args: list[str]) -> str:
    r = run_ok(["gh", "api"] + args)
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


def owners(include_fork: bool = False) -> list[str]:
    """The GHCR namespace the fleet publishes into, plus the token's own namespace on request.

    The registry that matters is the namespace the committed manifests name: `engine-build.yml`
    pushes to `ghcr.io/<repository_owner>`, and every launcher, roster and scan reads that one.
    A fork lane can publish under the token's login, so those tags are swept only when the
    operator asks for it with `--all-namespaces` (issue #4984).
    """
    out = [NAMESPACE.split("/", 1)[0]]
    if include_fork:
        login = gh(["user", "--jq", ".login"]).strip()
        if login and login not in out:
            out.append(login)
    return out


def packages(owner: str) -> list[str]:
    raw = gh([f"users/{owner}/packages?package_type=container&per_page=100", "--jq", ".[].name"])
    return [n for n in raw.splitlines() if n.startswith("llgenie/")]


def versions(owner: str, package: str) -> list[dict]:
    out, page = [], 1
    while True:
        batch = json.loads(gh([f"users/{owner}/packages/container/"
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


def report(namespace_owners: list[str], delete: bool, only: set[str] | None = None) -> int:
    keep = committed_tags()
    removed = kept = inspected = 0
    for user in namespace_owners:
        for package in packages(user):
            if only and package not in only:
                continue
            inspected += 1
            allowed = keep.get(package, set())
            if not allowed:
                print(f"[registry-tag-gc] {package}: no committed tag names this package; "
                      "refusing to touch it")
                continue
            published = versions(user, package)
            superseded = candidates(published, allowed)
            for version in superseded:
                tags = (version.get("metadata") or {}).get("container", {}).get("tags") or []
                print(f"superseded: {user}/{package}: {' '.join(tags)} (version {version['id']})")
                if delete:
                    gh(["--method", "DELETE", f"users/{user}/packages/container/"
                        f"{package.replace('/', '%2F')}/versions/{version['id']}"])
                    print(f"removed:    {user}/{package}: {' '.join(tags)}")
                    removed += 1
            kept += len(published) - len(superseded)
    print(f"[registry-tag-gc] {removed} version(s) removed, {kept} kept "
          f"({inspected} package(s) inspected across {len(namespace_owners)} namespace(s))"
          + ("" if delete else " — dry run: pass GC=1 to delete"))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Prune GHCR tags the committed fleet no longer names.")
    ap.add_argument("--delete", action="store_true", help="delete the superseded versions")
    ap.add_argument("--packages", default="", help="comma-separated package names to inspect")
    ap.add_argument("--owner", default="", help="restrict the sweep to one GHCR namespace")
    ap.add_argument("--all-namespaces", action="store_true",
                    help="also sweep the token's own namespace (a fork lane can publish there)")
    args = ap.parse_args(argv)

    namespace_owners = [args.owner] if args.owner else owners(args.all_namespaces)
    wanted = {p if "/" in p else f"llgenie/{p}" for p in args.packages.split(",") if p}
    if not wanted:
        wanted = {p for user in namespace_owners for p in packages(user)}
    if not wanted:
        print("[registry-tag-gc] no container packages are visible to this token", file=sys.stderr)
        return 1
    return report(namespace_owners, args.delete, wanted)


if __name__ == "__main__":
    raise SystemExit(main())
