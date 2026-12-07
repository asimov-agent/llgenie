#!/usr/bin/env python3
"""Resolve and audit the upstream base-image pins in `containers/base-pins.json`.

Why (issue #4984): the base images are content-addressed (`base_tag` is the sha256 of the
rendered base Dockerfile), so an upstream base that ships patched apt/pip packages is picked
up only when the rendered Dockerfile CHANGES. A bare `FROM ubuntu:24.04` never changes, so the
distro snapshot baked into every engine image stays frozen: measured 2026-12-02, 237 open
issues name `linux-libc-dev`, 77 `ffmpeg`, 64 `pillow` and 28 the Go `stdlib`, and each of the
four base images (base-cpu/base-cuda/base-rocm/base-vulkan) has exactly 3 published versions,
all created before 2026-11-01.

A pinned `FROM <ref>@sha256:<digest>` makes the snapshot explicit: the pin is what the image
was built from, refreshing it is a one-line change to the file, and the base tag — and every
engine tag built on it — moves with it.

    make refresh-base-pins     # resolve the live digest of every base ref and write the file
    make check-base-pins       # CI: every base ref a base Dockerfile renders is digest-pinned
"""
from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

from engine_skills import DEFAULT_BASE, RUNTIME_BASE, pin_base, render_base_dockerfile

REPO = Path(__file__).resolve().parents[1]
PINS_PATH = REPO / "containers" / "base-pins.json"
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")
#: Registry host for a bare `<image>:<tag>` ref. A ref whose first path segment contains a dot
#: is served by that host; everything else is Docker Hub.
GHCR = "ghcr.io"
HUB = "registry-1.docker.io"
#: Docker Hub answers a manifest only with a short-lived anonymous token.
HUB_AUTH = "https://auth.docker.io/token"
#: A base ref that ships with its own digest and is not in the pin file.
EXTERNAL = "ghcr.io/astral-sh/uv:0.9.5"


def base_pins() -> list[str]:
    """Every upstream base ref a base Dockerfile can pull, deduped and sorted."""
    refs = set(DEFAULT_BASE.values())
    refs.update(ref for ref in RUNTIME_BASE.values() if ref)
    return sorted(refs)


def _repo(ref: str) -> tuple[str, str]:
    """(registry host, repository path) for `<image>:<tag>`. A ref whose first path segment
    is a host lives on that host; a bare name is Docker Hub's `library/` namespace."""
    image, _, _ = ref.partition(":")
    first = image.split("/")[0]
    if "." in first:
        return first, image[len(first) + 1:]
    return HUB, image if "/" in image else f"library/{image}"


def registry_url(ref: str) -> str:
    """The manifest URL for `<image>:<tag>` on the registry that serves it."""
    host, repo = _repo(ref)
    tag = ref.partition(":")[2]
    return f"https://{host}/v2/{repo}/manifests/{tag}"


def hub_token(image: str, timeout: int = 20) -> str:
    """Docker Hub answers a manifest only with a short-lived anonymous pull token."""
    url = f"{HUB_AUTH}?service=registry.docker.io&scope=repository:{image}:pull"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310 (fixed auth host)
            return json.loads(response.read()).get("token", "")
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
        print(f"[base-pins] {image}: hub token denied ({exc})", file=sys.stderr)
        return ""


def load_pins(path: Path | None = None) -> dict[str, str]:
    """The committed pins; an absent or unreadable file means no pins."""
    try:
        data = json.loads((path or PINS_PATH).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
    return {ref: digest for ref, digest in data.items() if isinstance(digest, str)}


def save_pins(pins: dict[str, str], path: Path | None = None) -> None:
    (path or PINS_PATH).write_text(json.dumps(pins, indent=2, sort_keys=True) + "\n")


def resolve_digest(ref: str, timeout: int = 20) -> str:
    """The digest the registry answers for `ref`, or "" when it cannot answer."""
    host, repo = _repo(ref)
    headers = {"User-Agent": "llgenie-base-pins/1.0"}
    if host == HUB:
        token = hub_token(repo, timeout)
        if token:
            headers["Authorization"] = f"Bearer {token}"
    try:
        request = urllib.request.Request(registry_url(ref), headers=headers)  # noqa: S310 (host from a fixed map)
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response.read()
            digest = (response.headers.get("Docker-Content-Digest") or "").lower()
    except (urllib.error.URLError, OSError) as exc:
        print(f"[base-pins] {ref}: registry unreachable ({exc})", file=sys.stderr)
        return ""
    return digest if DIGEST_RE.match(digest) else ""


def refresh(resolve=resolve_digest) -> int:
    pins = load_pins()
    live = set(base_pins())
    #: A pin for a ref no base Dockerfile builds on any more is not a pin: it names an image
    #: the fleet never pulls, and leaving it in the file makes a base bump look incomplete.
    for ref in sorted(set(pins) - live):
        print(f"[base-pins] dropping {ref}: no base Dockerfile builds on it (issue #4984)")
        del pins[ref]
    moved = 0
    for ref in base_pins():
        digest = resolve(ref)
        if not digest:
            print(f"[base-pins] {ref}: no digest resolved, keeping the committed pin")
            continue
        if pins.get(ref) != digest:
            print(f"[base-pins] {ref}: {pins.get(ref, 'unpinned')} -> {digest}")
            pins[ref] = digest
            moved += 1
    if not pins:
        print("[base-pins] no base ref resolved a digest; nothing written", file=sys.stderr)
        return 1
    save_pins(pins)
    print(f"[base-pins] {len(pins)} pin(s) in containers/base-pins.json ({moved} moved)")
    return 0


def check() -> int:
    """Every base ref a base Dockerfile renders must carry a digest pin (issue #4984)."""
    pins = load_pins()
    missing = [ref for ref in base_pins() if not DIGEST_RE.match(pins.get(ref, ""))]
    if missing:
        for ref in missing:
            print(f"[base-pins] FAIL {ref}: no digest pin in containers/base-pins.json")
        print("[base-pins] run: make refresh-base-pins", file=sys.stderr)
        return 1
    bare = []
    for backend in DEFAULT_BASE:
        for ref in re.findall(r"^FROM (\S+)$", render_base_dockerfile(backend), re.MULTILINE):
            if ref != EXTERNAL and "@" not in ref:
                bare.append((backend, ref))
    if bare:
        for backend, ref in bare:
            print(f"[base-pins] FAIL {backend}: FROM {ref} renders without its pin")
        return 1
    print(f"[base-pins] OK — {len(pins)} base ref(s) pinned: {', '.join(sorted(pins))}")
    return 0


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "check"
    if cmd == "refresh":
        return refresh()
    if cmd == "check":
        return check()
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
