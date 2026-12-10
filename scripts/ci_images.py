#!/usr/bin/env python3
"""CI images (issue #117): the test image and the OpenSpec CLI image, published to GHCR once
per content change and PULLED by every CI job instead of being rebuilt in each one.

Each image is tagged with a hash of exactly the files it is built from:

    llgenie/test      containers/test/Dockerfile + tools/requirements.txt + tools/requirements-dev.txt
    llgenie/openspec  openspec/Dockerfile

    <LLGENIE_REGISTRY>/llgenie/<name>:<hash>     e.g. ghcr.io/asimov-agent/llgenie/test:3f2a9c0d1b7e

Commands (driven by make, never by hand):

    publish <name>  CI job `ci-images`: look the hash tag up; build linux/amd64 + linux/arm64 and
                    push it ONLY when it is missing (registry layer cache)   make publish-ci-images
                    The agent image also points GHCR :latest at that hash, including when the hash
                    is already published (no rebuild).
    pull <name>     every CI job: pull the tag (retrying a transport blip, issue #5017), tag it
                    llgenie/<name>:latest; a failure fails loudly, nothing is built   make test-image-pull
                    test and openspec pull the content hash. The agent image pulls GHCR :latest.
    ensure <name>   a dev host: pull the same tag `pull` uses, else build it here from the same
                    Dockerfile (an edited Dockerfile/lockfile is not published yet)  make test-image
    ref <name>      print the published content-hash ref                     make ci-image-refs
    latest <name>   print GHCR :latest                                       make agent-image-ref
    pushcheck <name>  publish-agent-image.yml: prove the credential can PUSH before the expensive
                    build — ask the registry for a push-scoped token, then initiate an empty blob
                    upload (the cheapest real write there is); the registry's own refusal is the
                    verdict                                              make agent-image-push-check
    installer-sha     measure the bytes the agent image's Hermes installer URL serves against the
                    sha256 pinned in containers/agent/Dockerfile, and fail when they differ — a
                    60-minute build that dies on the verify step is a slow way to learn the pin
                    aged (issue #6225)                             make agent-image-installer-sha
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

try:  # the subprocess policy seam (issue #797)
    from .proc import run_ok  # type: ignore
except ImportError:  # pragma: no cover - script mode
    from proc import run_ok  # type: ignore

try:  # issue #5014's registry vocabulary: manifest unknown vs registry unreachable
    from .engine_image import MANIFEST_UNKNOWN, UNREACHABLE, registry_unreachable  # type: ignore
except ImportError:  # pragma: no cover - script mode
    from engine_image import MANIFEST_UNKNOWN, UNREACHABLE, registry_unreachable  # type: ignore

REPO = Path(__file__).resolve().parent.parent
RUNTIME = os.environ.get("RUNTIME") or "docker"  # docker only (issue #112)
DEFAULT_REGISTRY = "ghcr.io/asimov-agent"  # the same default as engine_image.py and the Makefile
PLATFORMS = "linux/amd64,linux/arm64"  # Linux + Intel-macOS runners, Apple-Silicon dev hosts
# The agent image installs the Hermes CLI by BUILDING it. Under arm64 emulation that step alone
# runs for many minutes and the multi-arch publish job times out mid-install (measured: the
# installer was still on "Installing Python dependencies" past 900s). The bots run on
# GitHub-hosted ubuntu runners, which are amd64, so this image publishes amd64 only — no arm64
# consumer exists to justify paying that, and no other image is affected.
PLATFORMS_FOR = {"agent": "linux/amd64"}

#: The agents/ tree the agent image COPYs in and installs its llgenie lanes from (issue #2181).
#: It is a hash input too, so a changed lane profile moves the agent tag.
AGENT_AGENTS = "agents"

#: The checkout skill tree the bot legs preload with `hermes -s ...` (issue #3132). Unlike a lane's
#: agents/<lane>/skills it is not copied by provision_agent_profiles.py, so the image must carry it
#: into /repo/.hermes/skills before the post-provision registration runs. It is a hash input too:
#: a new or changed bot contract must move the agent tag.
AGENT_SKILLS = ".hermes/skills"

#: What a registry answers when a token is authenticated but not allowed to write the package.
#: Measured on a fork PR (PR #651, run 40339517705): GHCR refused the fork-head write with exactly
#: the first line. Same contract as scripts/engine_image.py (issue #155): a `pull_request` run's
#: token is scoped READ-ONLY to the base repo's packages, so a FORK head can never be granted the
#: write, and the only correct behaviour is to skip that publish loudly, not to red the job for a
#: permission GitHub will never give.
WRITE_DENIED = (
    "denied: installation not allowed to write organization package",
    "denied: permission_denied",
    "authorization failed: granted scopes",
    "denied: requested access to the resource is denied",
)


def _denied_write(output: str) -> bool:
    """True when the registry REFUSED a write this run's token can never be given (issue #155).

    Only inside a `pull_request` run: a push run's token CAN write this repo's packages, so a
    denial there is a real failure and must stay one. The message is what makes it a permission
    rather than a defect — a network error, a missing package or a bad tag never says
    `denied: installation …`.
    """
    if os.environ.get("GITHUB_EVENT_NAME") != "pull_request":
        return False
    lowered = (output or "").lower()
    return any(marker in lowered for marker in WRITE_DENIED)


def platforms(name: str) -> str:
    """The `--platform` list an image publishes for."""
    return PLATFORMS_FOR.get(name, PLATFORMS)
SOURCE = "https://github.com/" + (os.environ.get("GITHUB_REPOSITORY") or "asimov-agent/llgenie")

# The label that carries the tree's content hash INTO the built agent image, so an agent-leg
# preflight can prove the image it just resolved was built from THIS checkout (issue #2968).
AGENT_SOURCE_LABEL = "llgenie.agent.source"

# name -> (Dockerfile, the files COPYed into the build context next to it)
IMAGES: dict[str, tuple[str, tuple[str, ...]]] = {
    "test": ("containers/test/Dockerfile", ("tools/requirements.txt", "tools/requirements-dev.txt")),
    "openspec": ("openspec/Dockerfile", ()),
    # the bots' agent image (issues #222/#238/#248): the test image plus the Hermes CLI and the
    # git/gh/docker tooling a bot job needs. Its inputs include the install script it COPYs.
    # every file the Dockerfile COPYs belongs here: the hash tag is what makes "the image a job
    # uses" the image of THIS commit, so a changed install script must move the tag.
    # scripts/nerve_profile_check.py is a hash input because the build RUNS it (issue #611): a setting
    # whose module the selected profile does not register would be written and never read.
    # agents/ (the WHOLE lane tree, issue #2181) is a hash input because the build INSTALLS it:
    # a changed SOUL.md or skill must move the agent tag, or a stale image keeps running a lane
    # the repo no longer describes. scripts/agent_lanes_check.py is a hash input because the build
    # RUNS it to prove every manifest lane landed.
    # (issue #2669) the build now installs the lanes through the HOST's own seam, so the seam and
    # the two modules it imports are hash inputs too: an edit to the installer, the per-profile
    # writer/checker, or the byte-comparator must move the agent tag, exactly like an install-script
    # edit does — the image is the code of THIS commit, including the code path it installs with.
    "agent": ("containers/agent/Dockerfile", ("scripts/install_hermes_ci.sh",
                                              "scripts/agent_pip_guard.sh",
                                              "scripts/refresh_hermes_pm_digest.py",
                                              "scripts/apply_hermes_base_config.py",
                                              "scripts/seed_profile_hermes_env.py",
                                              "scripts/hermes_skills_register.py",
                                              "scripts/install_nerve_ci.sh",
                                              "scripts/nerve_profile_check.py",
                                              "scripts/agent_jev_preflight.sh",
                                              "scripts/agent_lanes_check.py",
                                              "scripts/provision_agent_profiles.py",
                                              "scripts/agent_profile_sync.py",
                                              "scripts/check_agent_profiles.py",
                                              # check_agent_profiles.py imports frontmatter() from
                                              # check_agent_skills.py (issue #577); the build-time
                                              # provisioning step needs it at the same bin dir.
                                              "scripts/check_agent_skills.py",
                                              "agents",
                                              ".hermes/skills")),
}


def registry() -> str:
    """OCI refs must be lowercase (a fork owner like Asimov-Agent)."""
    return os.environ.get("LLGENIE_REGISTRY", DEFAULT_REGISTRY).rstrip("/").lower()


def inputs(name: str, root: Path = REPO) -> list[Path]:
    """Every file the image is built from: the Dockerfile + each extra input.

    The agent image's ``agents`` entry is a DIRECTORY: it is expanded to every file under it, so
    ``tag`` hashes the whole lane tree (a SOUL.md edit moves the tag) and ``context`` places the
    tree in the build context. Other images' extras are single files.
    """
    dockerfile, extra = IMAGES[name]
    out = [root / dockerfile]
    for f in extra:
        p = root / f
        if p.is_dir():
            out.extend(sorted(child for child in p.rglob("*") if child.is_file()))
        else:
            out.append(p)
    return out


def tag(name: str, root: Path = REPO) -> str:
    """12 hex of sha256 over each input's repo path and bytes: same inputs, same tag."""
    h = hashlib.sha256()
    for p in inputs(name, root):
        h.update(p.relative_to(root).as_posix().encode() + b"\0" + p.read_bytes() + b"\0")
    if name == "agent":
        # The agent image is built FROM the test image's published tag, so a rebuilt base must
        # produce a new agent tag — otherwise the agent would keep an old base and its Hermes
        # toolchain would silently drift from the gates it has to run.
        h.update(b"base\0" + tag("test", root).encode() + b"\0")
    return h.hexdigest()[:12]


def build_args(name: str, root: Path = REPO) -> list[str]:
    """Extra build flags: the agent image pins the exact test image it builds FROM, and stamps
    its own tree's content hash as the `llgenie.agent.source` label (issue #2968).

    One seam feeds BOTH build paths (`_buildx_push` publish and `_build_local` fallback), so
    every agent image built from this change on carries the label `source_check` reads back.
    """
    if name == "agent":
        return ["--build-arg", f"TEST_IMAGE={ref('test', root)}",
                "--label", f"{AGENT_SOURCE_LABEL}={tag('agent', root)}"]
    return []


def local_name(name: str) -> str:
    """The name every make target already runs (TEST_IMG / OS_IMG)."""
    return f"llgenie/{name}:latest"


def ref(name: str, root: Path = REPO) -> str:
    return f"{registry()}/llgenie/{name}:{tag(name, root)}"


def latest_ref(name: str) -> str:
    """The moving GHCR tag. Agent pulls consume this; the content hash stays `ref`."""
    return f"{registry()}/llgenie/{name}:latest"


def pull_ref(name: str, root: Path = REPO) -> str:
    """The ref `pull` and `ensure` fetch.

    The agent image is always GHCR `:latest`. Test and OpenSpec stay on the content hash,
    so a lockfile edit still builds locally until that hash is published.
    """
    if name == "agent":
        return latest_ref(name)
    return ref(name, root)


def cache_ref(name: str, root: Path = REPO) -> str:
    """The registry layer-cache ref, keyed by the SAME content hash the image tag carries.

    A fixed `:buildcache` name (issue #2911, from #2891) meant any Dockerfile/lockfile change
    replayed against a content-unrelated namespace. The ref now names the exact content it
    caches: `llgenie/<name>:<12hex-tag>-buildcache`.
    """
    return f"{registry()}/llgenie/{name}:{tag(name, root)}-buildcache"


def _sh(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    print("[ci-images] $", " ".join(cmd), flush=True)
    # policy: run_ok — the caller inspects rc (issue #797, scripts/proc.py is the one seam).
    return run_ok(cmd, **kw)


#: The registry's own words for a tag that is really absent (issue #5018). Anything else that
#: makes the lookup fail is transport, not an answer about the tag. Measured on this host
#: (2026-12-02): a missing tag answers `ERROR: <ref>: not found`, an unreachable registry answers
#: `ERROR: failed to do request: Head "...": dial tcp ...: connect: connection refused`.
ABSENT_MARKERS = ("manifest unknown", "manifest for", "not found", "unknown name")


def _lookup_once(r: str) -> tuple[bool, str]:
    """One manifest lookup: `(found, reason)` in issue #5014's vocabulary.

    A non-zero exit is classified, not assumed: the registry's `not found`/`manifest unknown` is
    an answer about the tag, everything else says the registry was not reachable.
    """
    done = _sh([RUNTIME, "buildx", "imagetools", "inspect", r], capture_output=True, text=True)
    if done.returncode == 0:
        return True, ""
    out = f"{getattr(done, 'stdout', '') or ''}{getattr(done, 'stderr', '') or ''}".strip()
    lowered = out.lower()
    if any(marker in lowered for marker in ABSENT_MARKERS):
        return False, f"{MANIFEST_UNKNOWN}: {out[:120]}"
    return False, f"{UNREACHABLE}: {out[:120] or 'the lookup gave no answer'}"


def manifest_lookup(r: str, sleep=time.sleep) -> tuple[bool | None, int, str]:
    """Ask the registry for `r`, retrying a lookup that dies on transport (issue #5018).

    Returns `(answer, attempts, reason)`: `True` the tag is published, `False` the registry
    answered that it is absent, `None` the registry never answered — inconclusive, which is not
    evidence of a publish gap. Attempts and backoff are the pull's knobs.
    """
    attempts, backoff = _pull_defaults()
    answer, reason = None, ""
    for i in range(1, attempts + 1):
        answer, reason = _lookup_once(r)
        if answer or not registry_unreachable(reason):
            return answer, i, reason
        if i < attempts:
            print(f"[ci-images] manifest lookup {r} failed (attempt {i}/{attempts}): {reason}; "
                  f"retrying in {backoff * i:.1f}s", flush=True)
            sleep(backoff * i)
    return None, attempts, reason


def published(r: str) -> bool:
    """True only when a manifest lookup actually found the tag (issue #5018)."""
    return manifest_lookup(r)[0] is True


def context(name: str, root: Path = REPO) -> Path:
    """A temp build context holding exactly the hashed inputs (Dockerfile + lockfiles).

    Install scripts and the Dockerfile land at the context ROOT (flat), so the Dockerfile's COPY
    paths are their bare names. The agent image's whole agents/ tree — hashed the same way — is
    copied in under ``agents/`` preserving its repo subpaths: a flat copy would put every lane's
    ``SOUL.md`` on the same basename and the Dockerfile could not tell the profiles apart.
    """
    ctx = Path(tempfile.mkdtemp(prefix=f"ci-image-{name}-"))
    agents_root = root / AGENT_AGENTS
    skills_root = root / AGENT_SKILLS
    for p in inputs(name, root):
        if name == "agent" and agents_root in p.parents:
            dst = ctx / AGENT_AGENTS / p.relative_to(agents_root)
        elif name == "agent" and skills_root in p.parents:
            dst = ctx / AGENT_SKILLS / p.relative_to(skills_root)
        else:
            dst = ctx / p.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst)
    return ctx


def _pull_and_tag(name: str, r: str) -> int:
    rc = _sh([RUNTIME, "pull", r]).returncode
    if rc == 0:
        rc = _sh([RUNTIME, "tag", r, local_name(name)]).returncode
    return rc


#: Retry knobs for a failing pull (issue #5017): the same shape issue #5014 gave the engine pin
#: probe — bounded attempts, increasing backoff, env-tunable so the hermetic tests never sleep.
PULL_ATTEMPTS_DEFAULT = 3
PULL_BACKOFF_DEFAULT = 2.0


def _pull_defaults() -> tuple[int, float]:
    """The attempt count and base backoff, from `CI_IMAGE_PULL_ATTEMPTS` / `CI_IMAGE_PULL_BACKOFF`.

    A malformed value warns and falls back to the default instead of crashing the job (the
    warn-and-default shape the probe knobs use, issue #2973).
    """
    attempts, backoff = PULL_ATTEMPTS_DEFAULT, PULL_BACKOFF_DEFAULT
    raw = os.environ.get("CI_IMAGE_PULL_ATTEMPTS")
    if raw and raw.strip():
        try:
            attempts = int(raw)
        except ValueError:
            print(f"[ci-images] CI_IMAGE_PULL_ATTEMPTS={raw!r} is not an integer; "
                  f"using {PULL_ATTEMPTS_DEFAULT}", flush=True)
        if attempts < 1:
            print(f"[ci-images] CI_IMAGE_PULL_ATTEMPTS={raw!r} is below 1; using 1", flush=True)
            attempts = 1
    raw = os.environ.get("CI_IMAGE_PULL_BACKOFF")
    if raw and raw.strip():
        try:
            backoff = float(raw)
        except ValueError:
            print(f"[ci-images] CI_IMAGE_PULL_BACKOFF={raw!r} is not a number; "
                  f"using {PULL_BACKOFF_DEFAULT}", flush=True)
        if backoff < 0:
            print(f"[ci-images] CI_IMAGE_PULL_BACKOFF={raw!r} is negative; using 0", flush=True)
            backoff = 0.0
    return attempts, backoff


def pull_with_retry(name: str, r: str, sleep=time.sleep) -> tuple[int, int]:
    """Pull `r` up to `CI_IMAGE_PULL_ATTEMPTS` times with increasing backoff.

    Returns `(returncode, attempts used)`. A pull that succeeds on any attempt is a success, so a
    registry blip costs a retry instead of reddening the job (issue #5017).
    """
    attempts, backoff = _pull_defaults()
    rc = 1
    for i in range(1, attempts + 1):
        rc = _pull_and_tag(name, r)
        if rc == 0:
            if i > 1:
                print(f"[ci-images] {r} pulled on attempt {i}/{attempts}: the registry answered "
                      f"after a blip (issue #5017)", flush=True)
            return 0, i
        if i < attempts:
            print(f"[ci-images] pull {r} failed (attempt {i}/{attempts}); retrying in "
                  f"{backoff * i:.1f}s", flush=True)
            sleep(backoff * i)
    return rc, attempts


def publish(name: str, root: Path = REPO, force: bool = False) -> int:
    """CI only: build and push the content hash unless it is already on the registry.

    The agent image also points GHCR `:latest` at that hash. A hash that is already
    published is not rebuilt; `:latest` is still moved onto it, because that is the tag
    every agent pull fetches and an earlier publish of this hash did not create it.
    `force=True` (the publish-agent-image dispatch `force` input, issue #990) rebuilds and
    pushes even when the hash is already on the registry.
    """
    r = ref(name, root)
    if published(r) and not force:
        if name != "agent":
            print(f"[ci-images] {r} already published (inputs unchanged): nothing to build", flush=True)
            return 0
        latest = latest_ref(name)
        rc = _sh([RUNTIME, "buildx", "imagetools", "create", "-t", latest, r]).returncode
        if rc == 0:
            print(f"[ci-images] {r} already published; {latest} now points at it", flush=True)
        return rc
    ctx = context(name, root)
    try:
        # A registry cache ref that does not exist yet makes buildx fail to configure the
        # importer (the first publish of a NEW image), so only read a cache that is published.
        cache_flags = (["--cache-from", f"type=registry,ref={cache_ref(name, root)}"]
                       if published(cache_ref(name, root)) else [])
        tags = ["-t", r]
        if name == "agent":
            tags += ["-t", latest_ref(name)]
        # capture the push output so a fork-PR read-only denial (issue #155) can be recognised
        rc, out = _buildx_push(name, r, tags, cache_flags, ctx, root)
    finally:
        shutil.rmtree(ctx, ignore_errors=True)
    if rc == 0:
        shown = f"{r} and {latest_ref(name)}" if name == "agent" else r
        print(f"[ci-images] published {shown} ({PLATFORMS})", flush=True)
    elif _denied_write(out):
        # A `pull_request` run's token is scoped to the BASE repository: a FORK head is read-only
        # and GitHub refuses the write outright. That is a permission no fork PR can be given, not
        # a defect in the change, and the image was already built here — so the run SKIPS the
        # publish, loudly, and the change is published by the run that lands it on main
        # (issue #155; same contract as engine_image.py and tests/test_ci_publish_scope.py).
        print(f"::warning title=publish skipped::[ci-images] SKIP publish {r}: this run's "
              f"pull_request token cannot write {registry()} (a fork head is read-only, issue "
              f"#155); the image was built, and is published by the run that lands the change")
        print(f"[ci-images] SKIP publish {r}: pull_request token cannot write {registry()} "
              f"(issue #155)")
        return 0
    if rc != 0:
        print(f"[ci-images] FAIL push {r}", flush=True)
    return rc


def _buildx_push(name: str, r: str, tags: list[str], cache_flags: list[str],
                 ctx: Path, root: Path) -> tuple[int, str]:
    """The `docker buildx build --push` for publish(); returns (rc, captured output)."""
    done = _sh([RUNTIME, "buildx", "build", "--platform", platforms(name), *tags,
                *build_args(name, root),
                # links the GHCR package to the repo, so it gets the repo's visibility
                "--label", f"org.opencontainers.image.source={SOURCE}",
                *cache_flags,
                "--cache-to", f"type=registry,ref={cache_ref(name, root)},mode=max",
                "--push", str(ctx)], capture_output=True, text=True)
    out = f"{getattr(done, 'stdout', '') or ''}{getattr(done, 'stderr', '') or ''}".strip()
    if out:
        print(out, flush=True)
    return done.returncode, out


def _build_local(name: str, root: Path = REPO) -> int:
    """Build `llgenie/<name>:latest` from exactly the hashed inputs, in a temp context."""
    ctx = context(name, root)
    try:
        return _sh([RUNTIME, "build", "-t", local_name(name), *build_args(name, root), str(ctx)]).returncode
    finally:
        shutil.rmtree(ctx, ignore_errors=True)


def pull(name: str, root: Path = REPO) -> int:
    """CI jobs: pull the published tag. A push run never builds; a failed pull fails the job.

    The agent image pulls GHCR `:latest`. Test and OpenSpec pull the content hash.

    A pull that fails is retried (`pull_with_retry`, issue #5017), and an exhausted pull is
    classified against the registry manifest: a tag the registry *has* is reported as
    `UNREACHABLE`, never as a publish gap.

    One event-scoped exception (issue #2518): a `pull_request` run's token is read-only to the
    base registry (issue #155), so a PR whose own change MOVES a content hash can never have
    published that hash anywhere a later job of the same run could pull it. Measured on PR #2517
    (fork head): the image built green in `ci-images` while `lint`, `unit`, `install` and
    `cpu-health` all died at this pull. A `pull_request` run therefore DEFERS that publish to the
    landing run and builds the same Dockerfile locally — the pull-or-build fallback the OpenSpec
    gate has used since issue #1673 — so every consumer job runs its real work against the built
    image instead of red-ing on a permission GitHub will never grant. The deferral only fires when
    `published()` confirms the tag is genuinely absent: a published tag with a failing pull is a
    real failure. A push run keeps the hard failure — there, the publish already ran.
    """
    r = pull_ref(name, root)
    rc, attempts = pull_with_retry(name, r)
    if rc == 0:
        print(f"[ci-images] {local_name(name)} = {r}", flush=True)
        return 0
    answer, lookup_attempts, reason = manifest_lookup(r)
    if answer is None:
        # The registry never answered the lookup either, so nothing here proves the tag is
        # missing: an exhausted pull against an inconclusive lookup is a transport failure, not
        # a publish gap (issue #5018). The job still fails — it has no image to run.
        print(f"[ci-images] UNREACHABLE {r}: all {attempts} pull(s) failed and the manifest "
              f"lookup never answered after {lookup_attempts} attempt(s) ({reason}): inconclusive, "
              f"not a publish gap (issue #5018)", file=sys.stderr, flush=True)
        return 1
    if answer:
        # The tag IS on the registry, so every pull failed on transport. Calling that a publish
        # gap sends the reader after an image that is published (measured: main run 46942481390,
        # three jobs red on `test:faff8524969c` minutes after `ci-images` reported the tag
        # published and two sibling jobs pulled it). The job still fails — it has no image to
        # run — but it names the cause that is actually true (issue #5017).
        print(f"[ci-images] UNREACHABLE {r}: the registry has the manifest and all "
              f"{attempts} pull(s) failed: a transport failure, not a publish gap "
              f"(issue #5017)", file=sys.stderr, flush=True)
        return 1
    if os.environ.get("GITHUB_EVENT_NAME") == "pull_request":
        print(f"::warning title=publish deferred::[ci-images] DEFER publish {r}: this "
              f"pull_request run cannot publish the CI image its own change moved (its token "
              f"is read-only, issue #155); it builds {local_name(name)} from the same Dockerfile "
              f"here, and the run that lands this change publishes {r} (issue #2518)")
        print(f"[ci-images] DEFER publish {r}: building {local_name(name)} locally for this "
              f"run (issue #2518)", flush=True)
        return _build_local(name, root)
    print(f"[ci-images] {r} is not published: the ci-images job publishes it "
          f"(make publish-ci-images); CI jobs never build a CI image", file=sys.stderr, flush=True)
    return 1


def ensure(name: str, root: Path = REPO) -> int:
    """Dev host: the tag `pull` uses, else a local build of the same Dockerfile."""
    r = pull_ref(name, root)
    if registry():
        rc, attempts = pull_with_retry(name, r)
        if rc == 0:
            print(f"[ci-images] {local_name(name)} = {r} (pulled, not built)", flush=True)
            return 0
        answer, lookup_attempts, reason = manifest_lookup(r)
        if answer:
            print(f"[ci-images] UNREACHABLE {r}: the registry has the manifest and all "
                  f"{attempts} pull(s) failed (issue #5017); building {local_name(name)} here "
                  f"instead", flush=True)
            return _build_local(name, root)
        if answer is None:
            print(f"[ci-images] UNREACHABLE {r}: all {attempts} pull(s) failed and the manifest "
                  f"lookup never answered after {lookup_attempts} attempt(s) ({reason}): the "
                  f"registry is unreachable, not unpublished (issue #5018); building "
                  f"{local_name(name)} here instead", flush=True)
            return _build_local(name, root)
    print(f"[ci-images] {r} is not published (an edited Dockerfile or lockfile): "
          f"building {local_name(name)} here", flush=True)
    return _build_local(name, root)


def source_check(name: str = "agent", root: Path = REPO) -> int:
    """Prove the resolved local image was built from THIS tree (issue #2968).

    `ensure/pull agent` fetch the FLOATING published `:latest`, which only moves when a human
    dispatches `publish-agent-image.yml` (#2935). While that dispatch lags, the checkout's agent
    wiring (profiles, Hermes pin, Dockerfile) drifts from the published image, and legs running
    on the stale image died mid-job with cryptic profile errors (three issue-bot failures on
    2026-11-20). The build stamp (`llgenie.agent.source`, see `build_args`) makes that drift
    checkable, so this reads the label back off the resolved image and names the staleness at
    job start. Strict from the first run: images published before the stamp carry no label —
    exactly the stale state today's failures prove. This check never builds an image.
    """
    expected = tag(name, root)
    done = _sh([RUNTIME, "inspect", "--format",
                f'{{{{ index .Config.Labels "{AGENT_SOURCE_LABEL}" }}}}', local_name(name)],
               capture_output=True, text=True)
    if done.returncode != 0:
        print(f"[ci-images] source-check {name}: {local_name(name)} is not on this docker host — "
              f"run `python3 scripts/ci_images.py ensure {name}` first; this check never builds",
              file=sys.stderr, flush=True)
        return 1
    carried = (done.stdout or "").strip()
    remedy = (f"dispatch publish-agent-image.yml on main (issue #2935) so {latest_ref(name)} "
              f"points at this tree")
    if carried in ("", "<no value>", "map[]"):
        print(f"[ci-images] source-check {name}: STALE — the resolved {local_name(name)} carries "
              f"no {AGENT_SOURCE_LABEL} label: it predates the build stamp, so the published "
              f"image was not built from this checkout (tree source hash {expected}). Remedy: "
              f"{remedy}", file=sys.stderr, flush=True)
        return 1
    if carried != expected:
        print(f"[ci-images] source-check {name}: STALE — the resolved {local_name(name)} was "
              f"built from a different tree: the image labels its source {carried}, this checkout "
              f"hashes to {expected}. The published {latest_ref(name)} lags this checkout's agent "
              f"wiring (profiles, Hermes pin, Dockerfile). Remedy: {remedy}",
              file=sys.stderr, flush=True)
        return 1
    print(f"[ci-images] source-check {name}: OK — the resolved {local_name(name)} carries this "
          f"tree's source hash {expected}", flush=True)
    return 0


# --------------------------------------------------------------------------- the push pre-flight
def registry_parts() -> tuple[str, str, str]:
    """(scheme, host, owner) of the configured registry.

    `LLGENIE_REGISTRY` carries no scheme by default (`ghcr.io/asimov-agent`) and GHCR is https, so the
    scheme is filled in only when the value does not name one — a test stub points at `http://127.0.0.1`.
    The owner segment is what the package path and the default Basic user are built from.
    """
    reg = registry()
    scheme, sep, rest = reg.partition("://")
    if not sep:
        scheme, rest = "https", reg
    host, _, owner = rest.partition("/")
    return scheme, host, owner


def package(name: str) -> tuple[str, str]:
    """(base URL, the package path a publish writes) for `<registry>/llgenie/<name>`.

    With an owner (`ghcr.io/asimov-agent`) the path is `asimov-agent/llgenie/<name>`; a registry without
    one — a local stub — keeps `llgenie/<name>`.
    """
    scheme, host, owner = registry_parts()
    return f"{scheme}://{host}", (f"{owner}/llgenie/{name}" if owner else f"llgenie/{name}")


def _request(method: str, url: str, headers: dict[str, str]) -> tuple[int, str]:
    """(status, body) — an HTTP error is a RESULT here, never an exception.

    The registry's own refusal message is the verdict this target exists to print, so a 401/403 must
    come back as data rather than as a traceback that hides it. A request that never got an answer
    (DNS, connection refused, timeout) comes back as status 0 with the reason, so the caller fails with
    a sentence instead of a traceback too.
    """
    req = urllib.request.Request(url, data=b"", headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as e:
        return 0, str(getattr(e, "reason", e))


def pushcheck(name: str) -> int:
    """Prove the credential can PUSH `name` BEFORE the expensive build (issue #335).

    The publish job allows 60 minutes and the build is the costly part, so a credential that was
    never allowed to publish burns the whole run on a foregone conclusion. The verdict is available
    in seconds: ask the registry for a push-scoped token, then initiate the cheapest real write
    there is — an EMPTY blob upload, which sends no data (a refusal costs nothing, a success leaves
    no layer). Any 2xx means the credential may push; anything else prints the registry's own message
    and fails.
    """
    base, path = package(name)
    # Which env var supplied it, so a refusal names the principal that was refused (issue #5006):
    # the Actions job token can write packages it already created but is denied
    # `permission_denied: write_package` on a package that does not exist yet.
    source = next((var for var in ("GHCR_TOKEN", "GITHUB_TOKEN") if os.environ.get(var)), "")
    secret = os.environ.get(source)
    if not secret:
        print("[ci-images] push-check: no credential — set GHCR_TOKEN to the token the publish logs "
              "in with (publish-agent-image.yml uses secrets.GITHUB_TOKEN, packages: write — issue #413)",
              file=sys.stderr)
        return 1
    # The account that pushes: `publish-agent-image.yml` logs in as `github.actor`, so that is the
    # default here too (GITHUB_ACTOR is set by the runner) — GHCR_USER overrides it.
    user = (os.environ.get("GHCR_USER") or os.environ.get("GITHUB_ACTOR")
            or registry_parts()[2])
    service = base.split("://", 1)[-1]
    cred = base64.b64encode(f"{user}:{secret}".encode()).decode()
    status, body = _request("GET", f"{base}/token?service={service}&scope=repository:{path}:push",
                            {"Authorization": f"Basic {cred}"})
    if status == 0:
        print(f"[ci-images] push-check {path}: could not reach {base} for a push token: "
              f"{body.strip()[:400]}", file=sys.stderr)
        return 1
    if status != 200:
        print(f"[ci-images] push-check {path}: the registry refused a push-scoped token "
              f"({status}): {body.strip()[:400]}", file=sys.stderr)
        return 1
    try:
        token = json.loads(body)["token"]
    except (ValueError, KeyError, TypeError):
        print(f"[ci-images] push-check {path}: the token response carried no `token`: "
              f"{body.strip()[:400]}", file=sys.stderr)
        return 1
    status, body = _request("POST", f"{base}/v2/{path}/blobs/uploads/",
                            {"Authorization": f"Bearer {token}", "Content-Length": "0"})
    if 200 <= status < 300:
        print(f"[ci-images] push-check {path}: the credential from {source} may push — empty upload "
              f"accepted ({status})", flush=True)
        return 0
    if status:
        print(f"[ci-images] push-check {path}: the credential from {source} CANNOT push ({status}): "
              f"{body.strip()[:400]}", file=sys.stderr)
    else:
        print(f"[ci-images] push-check {path}: the upload could not reach {base}: "
              f"{body.strip()[:400]}", file=sys.stderr)
    return 1


#: The agent image's Hermes installer arrives over an unversioned URL (issue #2958). The
#: Dockerfile pins the sha256 of the bytes that URL serves and scripts/install_hermes_ci.sh
#: refuses to run anything else. `installer-sha` measures the live bytes against the pin so the
#: lane learns the pin has aged in one line, before an hour-long build dies on the verify step
#: (issue #6225, after main run 47613313178 failed exactly that way).
AGENT_DOCKERFILE = "containers/agent/Dockerfile"
INSTALLER_SHA_ARG = re.compile(r'ARG HERMES_INSTALL_SCRIPT_SHA="([0-9a-fA-F]{64})"')
INSTALLER_URL_ARG = re.compile(r'ARG HERMES_INSTALL_URL="([^"]+)"')


def installer_pin(text: str) -> str:
    """The sha256 the agent image pins the installer's content to (issue #2958)."""
    match = INSTALLER_SHA_ARG.search(text)
    if not match:
        raise ValueError(f"{AGENT_DOCKERFILE} pins no HERMES_INSTALL_SCRIPT_SHA")
    return match.group(1).lower()


def installer_url(text: str) -> str:
    """The unversioned URL the agent image fetches the installer from."""
    match = INSTALLER_URL_ARG.search(text)
    if not match:
        raise ValueError(f"{AGENT_DOCKERFILE} declares no HERMES_INSTALL_URL")
    return match.group(1)


def installer_drift(pin: str, body: bytes) -> str:
    """The finding when the served bytes are not the pinned ones; '' when they match."""
    got = hashlib.sha256(body).hexdigest()
    if got == pin:
        return ""
    return f"installer content drift: the URL serves sha256 {got}, the Dockerfile pins {pin}"


def installer_sha(root: Path = REPO, body: bytes | None = None) -> int:
    """Compare the pinned installer sha with the bytes the URL serves (or with `body`)."""
    text = (root / AGENT_DOCKERFILE).read_text(encoding="utf-8")
    pin, url = installer_pin(text), installer_url(text)
    served = body
    if served is None:
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                served = response.read()
        except (urllib.error.URLError, OSError) as exc:
            print(f"[ci-images] installer-sha: cannot reach {url}: {exc}", file=sys.stderr)
            return 1
    drift = installer_drift(pin, served)
    if drift:
        print(f"[ci-images] installer-sha: {drift}. Re-measure with `curl -fsSL {url} | sha256sum` "
              f"and bump ARG HERMES_INSTALL_SCRIPT_SHA in the same commit (issue #6225).",
              file=sys.stderr)
        return 1
    print(f"[ci-images] installer-sha OK: {url} serves exactly the pinned sha256 {pin}", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="CI images on GHCR: publish once per hash, pull everywhere")
    ap.add_argument("cmd", choices=("publish", "pull", "ensure", "ref", "tag", "latest",
                                    "pushcheck", "source-check", "installer-sha"))
    ap.add_argument("names", nargs="*", default=list(IMAGES), help=f"default: {' '.join(IMAGES)}")
    ap.add_argument("--force", action="store_true",
                    help="publish: rebuild + push even when the content hash is already on the "
                         "registry (the publish-agent-image dispatch `force` input, issue #990)")
    ap.add_argument("--from-file", help="installer-sha: compare against the bytes in this file "
                                        "instead of fetching the URL (the hermetic proof path)")
    a = ap.parse_args(argv)
    if a.cmd == "installer-sha":
        return installer_sha(body=Path(a.from_file).read_bytes() if a.from_file else None)
    for n in a.names:
        if n not in IMAGES:
            ap.error(f"unknown image {n!r} (have {', '.join(IMAGES)})")
    if a.cmd in ("ref", "tag", "latest"):
        for n in a.names:
            if a.cmd == "ref":
                print(ref(n))
            elif a.cmd == "tag":
                print(tag(n))
            else:
                print(latest_ref(n))
        return 0
    run = {"publish": publish, "pull": pull, "ensure": ensure, "pushcheck": pushcheck,
           "source-check": source_check}[a.cmd]
    rc = 0
    for n in a.names:
        if a.cmd == "publish":
            rc = publish(n, force=a.force) or rc
        else:
            rc = run(n) or rc
    return rc


if __name__ == "__main__":
    sys.exit(main())
