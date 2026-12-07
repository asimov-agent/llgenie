#!/usr/bin/env python3
"""Build / run llgenie engine images (one per engine x backend x GPU arch).

  python3 scripts/engine_image.py build-base <backend> [--push]       # shared toolchain base
  python3 scripts/engine_image.py build <engine> [--backend B] [--variant V] [--force] [--push]
  python3 scripts/engine_image.py run   <engine> [--backend B] [--variant V] --model M [--port 11434]
  python3 scripts/engine_image.py tag   <engine> [--backend B] [--variant V]
  python3 scripts/engine_image.py matrix [--json]     # every engine x variant in params/

Images are built ONLY from the committed, frozen parameters in
containers/engines/params/<engine>.json (generated from the skill by
`make engine-params`). The build does not read skills. The binary-file check
reads the same generated manifest (containers/engines/binaries.json: the file
each image must contain + the version/help flags it answers), never a skill.
The variant defaults to the
one matching this machine's GPU arch (e.g. cuda-sm89), else <backend>-portable.

`build` is a no-op when the tag already exists locally (or can be pulled from
LLGENIE_REGISTRY): the tag encodes the pin, a hash of the frozen variant +
Dockerfile + entrypoint + runner, and the variant, so a rebuild happens only
when the generated parameters change.

`run` starts the image detached, publishes the OpenAI API on
127.0.0.1:<port> (host) -> 11434 (container), mounts ~/models at /models,
waits until /v1/models answers and prints the base_url for AI harnesses.
"""
from __future__ import annotations

import argparse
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine_skills as es  # noqa: E402
from engine_cell_headroom import disk_floor, local_build, runner_label  # noqa: E402  # issue #6341: per-cell headroom
import pack_contract  # noqa: E402  # the pack model contract (issue #2909)
import hf_auth  # noqa: E402
from proc import run_ok, run_live  # noqa: E402  the subprocess policy seam (issue #797)

# Generated with the params (make generate-engine-params): engine -> variant ->
# {binary, flags}. The binary-file check reads it instead of a skill, so the
# probe checks the same generated files the image was built from (issue #204).
BINARIES_FILE = es.BINARIES_PATH


def runtime_answers(rt: str) -> bool:
    """The container engine behind `rt` is reachable (`<rt> info` exits 0)."""
    if not shutil.which(rt):
        return False
    try:
        return subprocess.run([rt, "info"], capture_output=True, timeout=20).returncode == 0  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
    except (OSError, subprocess.TimeoutExpired):
        return False


# ---- macOS: Docker may run in a Colima VM (issue #112) -------------------------
# llgenie never starts, stops, or rewrites that VM (issue #120). A stopped VM or
# broken VM DNS is reported; the operator starts the engine. Linux is never touched.
COLIMA_DNS = ("1.1.1.1", "8.8.8.8")
DNS_PROBE_HOST = "ghcr.io"  # the registry every engine image comes from


def _colima(*args: str, timeout: int = 60) -> subprocess.CompletedProcess | None:
    """Colima is never invoked (issue #120). The args are ignored so no VM is started,
    stopped, or SSH'd into."""
    del args, timeout
    print("[llgenie] refusing to run colima (issue #120)", flush=True)
    return None


def vm_dns_ok(host: str = DNS_PROBE_HOST) -> bool:
    """Never probes the Colima VM. A live runtime is enough; Colima is not called."""
    del host
    return runtime_answers(RUNTIME)


def colima_health() -> str:
    """'' when the container runtime answers, else 'stopped'. Never calls Colima."""
    return "" if runtime_answers(RUNTIME) else "stopped"


def colima_repair_command() -> list[str]:
    """The command an operator would run. llgenie never executes it (issue #120)."""
    return ["colima", "start", *[a for ip in COLIMA_DNS for a in ("--dns", ip)]]


def vm_dns_fix_command() -> list[str]:
    """Point the running VM at COLIMA_DNS right away (its /etc/resolv.conf), and restart
    dockerd so the daemon's own resolver picks them up."""
    conf = "".join(f"nameserver {ip}\\n" for ip in COLIMA_DNS)
    return ["ssh", "--", "sudo", "sh", "-c",
            f"printf '{conf}' > /etc/resolv.conf && (systemctl restart docker 2>/dev/null || true)"]


def ensure_container_env(platform_name: str | None = None) -> bool:
    """Report whether the container runtime answers. Never starts Colima (issue #120):
    a stopped VM, a missing runtime, or broken VM DNS is the operator's job. True when
    the runtime answers, and always True off macOS (Linux brings its own engine)."""
    if (platform_name or sys.platform) != "darwin":
        return True
    if runtime_answers(RUNTIME):
        return True
    print(f"[llgenie] '{RUNTIME}' does not answer; Colima is not started (issue #120)", flush=True)
    return False


RUNTIME = os.environ.get("RUNTIME") or "docker"  # docker only (issue #112)
# The CI-published, CI-tested images. The default lives here, not only in the Makefile, so
# `llgenie` run straight from ~/bin pulls a picked engine on first use with no setup.
# LLGENIE_REGISTRY overrides it (a fork's GHCR); LLGENIE_REGISTRY= (empty) = local images only.
DEFAULT_REGISTRY = "ghcr.io/asimov-agent"
REGISTRY = os.environ.get("LLGENIE_REGISTRY", DEFAULT_REGISTRY).rstrip("/").lower()  # OCI refs must be lowercase
# Write the registry layer cache back on a NON-push build. Set ONLY by a workflow whose trigger is
# owner/collaborator dispatch AND whose build job logs into the registry (engine-build.yml, #1694):
# a fork-PR or local build must never write the shared cache (issues #155/#638). The cache READ
# below is unconditional when REGISTRY is set; the WRITE is the privileged half.
CACHE_WRITE = os.environ.get("LLGENIE_CACHE_WRITE") == "1"


def _sh(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    print("[engine-image] $", " ".join(cmd), flush=True)
    # policy: run_ok — the caller inspects rc (issue #797, scripts/proc.py is the one seam).
    r = run_ok(cmd, **kw)
    if r.returncode != 0:
        # a failing buildx build must print why: run_ok captures the child's streams, so
        # without this the surfaced error never reaches the CI log (plain-progress buildx
        # output was being swallowed -> a 14s buildx failure looked like a silent FAIL).
        for stream_name, stream in (("stdout", r.stdout), ("stderr", r.stderr)):
            if stream and stream.strip():
                sys.stderr.write(f"[engine-image] <{stream_name} of: {' '.join(cmd)}>\n")
                sys.stderr.write(stream if stream.endswith("\n") else stream + "\n")
                sys.stderr.flush()
    return r


def _sh_live(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    """Run a LONG build step, streaming both streams to this process's log as they are written.

    Deliberately separate from `_sh`: `_sh` CAPTURES so a short command's failure can be re-surfaced
    in one block, which is right for a probe and wrong for a build. A cold HIP/nvcc compile runs for
    30-60 minutes, so captured output means the run log is silent for that whole window — and when the
    runner SIGKILLs the build (`make: Killed`, run 41696864556) the log carries no compiler progress
    to say which step died (issue #2089). `_sh_live` hands the child this process's own descriptors
    (proc.py's `run_live` policy), so `--progress=plain` output lands line by line. Same `rc`
    contract: the caller inspects `returncode`; nothing is captured, so nothing is re-surfaced.
    """
    print("[engine-image] $", " ".join(cmd), flush=True)
    return run_live(cmd, **kw)


def image_exists(tag: str) -> bool:
    return subprocess.run([RUNTIME, "image", "inspect", tag], capture_output=True).returncode == 0  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)


def image_platform(tag: str) -> str:
    """os/arch[/variant] the local image was built for (e.g. linux/amd64), or ""."""
    try:
        r = subprocess.run([RUNTIME, "image", "inspect", "-f",  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
                            "{{.Os}}/{{.Architecture}}{{if .Variant}}/{{.Variant}}{{end}}", tag],
                           capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    out = r.stdout.strip()
    return out if r.returncode == 0 and re.fullmatch(r"[a-z0-9]+/[a-z0-9_]+(/[a-z0-9]+)?", out) else ""


def load_params(engine: str) -> dict:
    """Generated params only (never a skill). Accepts the id or the registry engine name."""
    path = es.params_path(engine)
    if not path.exists():
        for cand in es.PARAMS_DIR.glob("*.json"):
            if json.loads(cand.read_text()).get("engine") == engine:
                path = cand
                break
    if not path.exists():
        raise SystemExit(f"[engine-image] no frozen params for {engine} ({path}); the engine has no "
                         f"container image (metal-only, opt-out or not servable) or run: make engine-params")
    return json.loads(path.read_text())


def resolve(engine: str, backend: str | None, variant: str | None = None) -> dict:
    params = load_params(engine)
    if variant:
        if variant not in params["variants"]:
            raise SystemExit(f"[engine-image] {engine}: no variant {variant} (have {', '.join(params['variants'])})")
        return es.image_spec(params, variant)
    hw = es.detect_hardware()
    b = backend or hw["backend"]
    return es.image_spec(params, es.pick_variant(params, b, {**hw, "backend": b}))


def _cache_exists(cache_ref: str) -> bool:
    """True when the registry layer-cache image exists (the cache-existence probe).

    `docker buildx imagetools inspect` issues the same registry manifest GET that the
    `--cache-from`/`--cache-to` flags would. A non-zero exit means the ref is absent —
    either the cache was never seeded (#1842, read side) or the engine's package is not
    on the registry yet (#1880, write side). Both sides tolerate the absence (build cold)
    rather than red; this is the single probe they share.
    """
    if not REGISTRY:
        return False
    return _sh([RUNTIME, "buildx", "imagetools", "inspect", cache_ref], capture_output=True).returncode == 0


def _tags_list_http(ref: str) -> tuple:
    """The tag list of the PACKAGE `ref` lives under: (tags | None, verdict, reason).

    `verdict` is `"ok"` (a list, possibly empty), `"absent"` (the package has no manifest: HTTP 404)
    or `"error"` (registry unreachable). GHCR read pattern reused from `_digest_http`: an anonymous
    pull-token exchange, then `GET /v2/<package>/tags/list?n=1` — measured live 2026-11-23 against
    `asimov-agent/llgenie/edge0` (200 + tags) and an unpublished package name (404).
    """
    host, _, rest = ref.partition("/")
    name, _, _tag = rest.rpartition(":")
    try:
        tok = urllib.request.urlopen(
            f"https://{host}/token?service={host}&scope=repository:{name}:pull", timeout=30).read()
        token = json.loads(tok)["token"]
    except urllib.error.HTTPError as e:  # noqa: BLE001 - a rejected scope is not a published package
        return None, "absent", str(e)[-200:]
    except Exception as e:  # noqa: BLE001 - no token means the registry is unreachable
        return None, "error", str(e)[-200:]
    req = urllib.request.Request(f"https://{host}/v2/{name}/tags/list?n=1", headers={
        "Authorization": f"Bearer {token}", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read()).get("tags") or [], "ok", ""
    except urllib.error.HTTPError as e:  # 404 = the package was never published
        return None, ("absent" if e.code == 404 else "error"), str(e)[-200:]
    except Exception as e:  # noqa: BLE001 - an unreachable registry is not a verdict about the package
        return None, "error", str(e)[-200:]


def _package_published(cache_ref: str, attempts: int = 3) -> bool:
    """True when the image PACKAGE the cache ref lives under is published on the registry.

    The write side's question is not "does the cache tag exist" (that is the read probe's question,
    and a never-seeded cache answers it NO forever) but "does buildx have a package to create the
    cache tag under". The #1880 hard `not found` fires only when the PACKAGE is absent; a package
    that exists with any tag can take a new `-buildcache` tag. So the seeding decision reads the
    package's tag list, not the cache ref's manifest (issue #3017).

    Fail-closed: an absent package, an empty tag list, or a registry that stays unreachable after
    the retries all mean "not published" — the same skip the seam performs today.
    """
    if not REGISTRY:
        return False
    reason = ""
    for i in range(attempts):
        tags, verdict, reason = _tags_list_http(cache_ref)
        if verdict == "ok":
            return bool(tags)
        if verdict == "absent":
            return False
        if i + 1 < attempts:
            print(f"[engine-image] package lookup for {cache_ref} failed "
                  f"(attempt {i + 1}/{attempts}): {reason}; retrying", flush=True)
            time.sleep(5 * (i + 1))
    print(f"[engine-image] package lookup for {cache_ref} unreadable after {attempts} attempts: "
          f"{reason}", flush=True)
    return False


def _cache_read_args(cache_ref: str, exists: bool | None = None) -> list[str]:
    """`--cache-from type=registry` for the read, tolerating a never-seeded cache image.

    The registry layer cache for a cell may not exist yet — a new engine/variant's first build,
    or a cache the sweep has not warmed (e.g. `tensorfold`'s `buildcache-cuda`, issue #1842).
    buildx `--cache-from type=registry,ref=<missing>` hard-fails the WHOLE build with
    `manifest unknown`, turning a cold build (a cost in time) into a red cell on the build-and-
    verify sweep. We probe the ref with `docker buildx imagetools inspect` — the same registry
    manifest GET the import would issue — and, when the image is absent, build COLD rather than
    red. The absence is a recorded decision (a printed note), not a silent skip (#1796). The
    write (`--cache-to`) is untouched: the first cold build seeds the cache for its next run.

    `exists` threads a probe result already computed by the caller — `_buildx` probes the ref
    ONCE at the top and passes the result to BOTH the read and the write, on the push and the
    local branches alike, so the probe is never issued twice per build.
    """
    if exists is None:
        exists = _cache_exists(cache_ref)
    if not exists:
        print(f"[engine-image] registry cache {cache_ref} absent -> cold build (cache read skipped; #1842)",
              flush=True)
        return []
    return ["--cache-from", f"type=registry,ref={cache_ref}"]


def _cache_write_args(cache_ref: str, exists: bool | None = None,
                      package_exists: bool | None = None) -> list[str]:
    """`--cache-to type=registry` for the write, decided by a ladder and not by the read probe.

    Three states, one decision each (issue #3017):

    1. the cache image EXISTS -> the write is emitted unchanged (today's behaviour: the namespace is
       replayed and re-exported for the next run);
    2. the cache image is ABSENT and the engine's PACKAGE is published on the registry -> the write
       IS emitted: this is the seeding build. `--cache-to type=registry,ref=<missing-cache-tag>`
       only hard-fails when the ref's parent PACKAGE is not there for buildx to create the tag under
       (#1880), so a published package takes the new tag and the namespace finally exists;
    3. the cache image is ABSENT and the PACKAGE has never been published -> build COLD with no
       write, the #1880 tolerance the note records.

    The write side used to share the read side's single probe of the cache ref, which conflated
    states 2 and 3: a namespace that has never been seeded answers that probe NO forever, so it can
    never seed and every rebuild stays cold (measured: runs 44404039696 / 44925052309 print the skip
    line and `asimov-agent/llgenie/edge0` carries no `-buildcache` tag). State 2 is now asked with
    `_package_published`, the package's tag list.

    `exists` threads a probe result already computed by the caller — `_buildx` probes the cache ref
    ONCE at the top and passes the result to BOTH the read and the write, on the push and the local
    branches alike, so the probe is never issued twice per build. `package_exists` follows the same
    rule: when it is not threaded, this function asks the registry at most once, and only on the
    absent-cache branch (a present cache never consults it).
    """
    if exists is None:
        exists = _cache_exists(cache_ref)
    if exists:
        return ["--cache-to", f"type=registry,ref={cache_ref},mode=max"]
    if package_exists is None:
        package_exists = _package_published(cache_ref)
    if not package_exists:
        print(f"[engine-image] registry cache {cache_ref} absent -> cold build (cache write skipped; #1880)",
              flush=True)
        return []
    print(f"[engine-image] registry cache {cache_ref} absent -> seeding it (package published)",
          flush=True)
    return ["--cache-to", f"type=registry,ref={cache_ref},mode=max"]


def _buildx(tag: str, ctx: str, push: bool, cache_ref: str, force: bool = False,
            no_cache_export: bool = False) -> int:
    """docker buildx with a registry layer cache: unchanged layers are reused
    across CI runs and machines (cache_ref = <registry>/<tag>-buildcache — the ref is
    keyed by the content hash the image tag already carries, issue #2891).

    `force` (issue #638) is a REAL rebuild: `--no-cache`, and the registry cache is not read,
    so a fully cached build can no longer re-tag the previous layers.

    `no_cache_export` (issue #1915) says this cell's local build must NOT export a registry
    cache, so it can run on the cheap docker driver: a cell whose image cannot afford the
    docker-container driver's export+load path (which writes the whole image as a tar AND
    unpacks it into dockerd, ~3x the unpacked image) is verified on the driver that builds
    straight into the daemon instead of dying ENOSPC.
    """
    # Does THIS build export a registry cache? Only a local build can carry the flag, a push
    # streams to the registry (no local export at all), and `force` consults neither cache
    # side — so a forced build has nothing to export even when the flag is set. That is the
    # bug issue #1915 fixes: the driver gate read `not CACHE_WRITE` alone, so a FORCED
    # verification build (no cache args at all) still paid the container driver's ~3x disk.
    cache_export = bool(CACHE_WRITE and REGISTRY and not push and not force and not no_cache_export)
    # Probe the registry cache ONCE (a single `imagetools inspect` per build) and thread the
    # result through both sides, so a build never issues one probe per side on the same ref
    # (issue #1880's shared-probe contract). A forced LOCAL build consults neither side (no
    # read on force, no write without push), so it issues no probe at all — `_cache_exists`
    # also short-circuits (no probe) when REGISTRY is unset. `cache_args` (the read side) is
    # computed only where it is used: the push branch appends it; the local branch builds its
    # own read args at the point of use, so computing it here would double-call the helper.
    # The package-existence probe (issue #3017, the seeding case) is not threaded here on purpose:
    # it is reached INSIDE `_cache_write_args` only when a write is actually being decided AND the
    # cache ref is absent, so a build issues at most one cache-ref probe and one package probe, and
    # a forced / read-only / present-cache build issues neither.
    cache_exists = _cache_exists(cache_ref) if ((push or not force) and not no_cache_export) else False
    cache_args = [] if (force or not push) else _cache_read_args(cache_ref, cache_exists)
    no_cache = ["--no-cache"] if force else []
    if push and REGISTRY:
        # push ONLY the registry-qualified tag (a bare llgenie/... tag would go to Docker Hub)
        cmd = [RUNTIME, "buildx", "build", "--progress=plain", "-t", f"{REGISTRY}/{tag}", *no_cache, *cache_args,
               *_cache_write_args(cache_ref, cache_exists), "--push", ctx]
        # The compile itself: streamed, not captured (a cold HIP/nvcc build is 30-60 min of progress,
        # issue #2089). The post-build pull/tag below stay captured `_sh` — they are short and their
        # failure is re-surfaced in one block.
        rc = _sh_live(cmd).returncode
        if rc == 0:  # make the image available locally under its bare tag too
            _sh([RUNTIME, "pull", f"{REGISTRY}/{tag}"], capture_output=True)
            _sh([RUNTIME, "tag", f"{REGISTRY}/{tag}", tag], capture_output=True)
        return rc
    # Local build (PRs from forks have no push rights): the `default` (docker)
    # builder sees locally loaded base images; the published cache is read-only.
    # Only name it when it exists — a fresh Colima on the macOS runner has no
    # builder called "default" and buildx errors instead of falling back.
    cmd = [RUNTIME, "buildx", "build", "--progress=plain"]
    # The legacy docker-driver builder sees locally loaded base images, but only the
    # docker-container driver can EXPORT a registry cache (docker driver -> "Cache export
    # is not supported for the docker driver"). When CACHE_WRITE=1 we are about to add
    # `--cache-to type=registry`, so stay on the ACTIVE builder — the docker-container
    # instance setup-buildx-action created and `--use`d (engine-build.yml) — rather than
    # overriding it with the driver that cannot write. When CACHE_WRITE is unset the build
    # only READS the registry cache (both drivers support `--cache-from type=registry`),
    # so preferring `default` for locally-loaded images is still correct, and it alone
    # avoids the fresh-Colima case (no default builder -> buildx must not error).
    if not cache_export and _sh([RUNTIME, "buildx", "inspect", "default"], capture_output=True).returncode == 0:
        cmd += ["--builder", "default"]
    cmd += [*no_cache, "-t", tag, "--load"]
    if REGISTRY and not force and not no_cache_export:
        # reuses `cache_exists` (computed once above) so the local build is also a single
        # probe — not one per side (issue #1880's shared-probe contract)
        cmd += _cache_read_args(cache_ref, cache_exists)
        # A verification-only engine-build run (push=false) still warms the shared cache for the
        # NEXT run of the same cell — that is the whole point of the build-and-verify sweep, which
        # reads a cold cache on every fresh runner otherwise (#1694). The write is privileged: it
        # runs only when LLGENIE_CACHE_WRITE=1, set solely by the owner-guarded engine-build
        # dispatch job (never a PR/fork/local build), so a read-only runner never attempts it.
        if CACHE_WRITE:
            cmd += _cache_write_args(cache_ref, cache_exists)
    elif no_cache_export:
        # A cell whose image cannot fit the container driver's export+load path: the docker
        # driver that IS chosen above cannot import a registry cache either, so the build is
        # cold. Printed, never a silent skip (#1796) — and the cache is still warmed by the
        # cell's publish runs, which stream to the registry without a local export.
        print(f"[engine-image] {tag}: local build runs on the docker driver (no cache export) — "
              f"its image cannot afford the container driver's export+load on a hosted runner "
              f"(issue #1915)", flush=True)
    # Same reason as the push branch: the local build IS the long compile — stream it.
    return _sh_live(cmd + [ctx]).returncode


def _available(tag: str) -> bool:
    """Local image, or published one (pulled + retagged): no rebuild needed."""
    if image_exists(tag):
        return True
    if REGISTRY and _sh([RUNTIME, "pull", f"{REGISTRY}/{tag}"], capture_output=True).returncode == 0:
        _sh([RUNTIME, "tag", f"{REGISTRY}/{tag}", tag], check=True)
        return True
    return False


# Issue #5049: `llgenie/base-<backend>:<hash>` written into a committed cell Dockerfile is an
# INTERNAL pin, never published (issue #5022). Only _combine_base_stage turns it into a stage inside
# the same buildx invocation, so any text a route hands the builder must not still carry it - that is
# exactly the shape RUN 41971301136 / job 127060077658 measured (unrewritten
# `FROM llgenie/base-cpu:<sha>` -> docker.io -> `insufficient_scope`). A registry-qualified
# `FROM <host>/.../llgenie/base-<backend>:<tag>` names a published image and is allowed.
UNPUBLISHED_BASE_REF = re.compile(r"^FROM\s+llgenie/base-", re.M)
# Every route in this module that can put a Dockerfile into a build context. `collect` delegates to
# `build`, so guarding `build` guards it too; the name is listed so the coverage is inspectable.
CELL_BUILD_ROUTES = ("build_base", "build", "collect")


def _no_unpublished_base_ref(text: str, route: str) -> str:
    """Refuse a Dockerfile that still names the internal, unpublished base tag.

    Returns the text when it is safe to hand to the builder; raises SystemExit otherwise, naming the
    route and the offending line so a new route that forgets the seam fails loudly, not silently.
    """
    match = UNPUBLISHED_BASE_REF.search(text)
    if match:
        line = text[: match.start()].count("\n") + 1
        raise SystemExit(
            f"[engine-image] {route}: the Dockerfile handed to the builder still names the internal, "
            f"unpublished base tag at line {line}: {text[match.start():match.end() + 40].splitlines()[0]!r}. "
            "Route it through _combine_base_stage (issue #5049)."
        )
    return text


def build_base(backend: str, force: bool = False, push: bool = False) -> int:
    """Shared toolchain base for one backend (containers/engines/base/Dockerfile.<backend>)."""
    tag = es.base_tag(backend)
    if not force and _available(tag):
        print(f"[engine-image] base {tag} available -> no rebuild")
        return 0
    with tempfile.TemporaryDirectory(prefix="llgenie-base-") as ctx:
        (Path(ctx) / "Dockerfile").write_text(
            _no_unpublished_base_ref((es.BASE_DIR / f"Dockerfile.{backend}").read_text(), "build_base")
        )
        # Cache namespace keyed by the base tag's content digest (issue #2891): a changed
        # rendered base Dockerfile gets a FRESH cache namespace instead of a stale one.
        rc = _buildx(tag, ctx, push, f"{REGISTRY}/{tag}-buildcache", force=force)
    print(f"[engine-image] {'built' if rc == 0 else 'FAIL'} base {tag}")
    return rc


def _combine_base_stage(backend: str, derived: str, base: str) -> str:
    """Merge the backend toolchain base into the derived Dockerfile as an internal stage.

    On the docker-container buildx driver a base left by a PREVIOUS buildx invocation is never
    resolvable by a later `FROM` — probe-verified: `-t`, `--load` and `--output type=image,name=`
    all leave the image outside the build that runs the next `FROM <base>`, which falls through
    to the registry and is denied (RUN 41971301136, job 127060077658: base `--load` onto the
    container builder -> derived `FROM llgenie/base-cpu:<sha>` -> docker.io `insufficient_scope`).
    A derived cell that `FROM`s a separately-built base therefore cannot build on the
    cache-capable driver unless the base is a STAGE INSIDE THE SAME invocation. We alias the
    base's top-level `FROM` and point the derived `FROM <base>` at that stage: one buildx build,
    no registry dependency, and `--load` of the ONE image lands the whole tree in the daemon.

    The read-only verification cell has no push rights, so this is the only correct shape there;
    the docker `default` driver (read-only fork/PR path) still builds base and derived as one
    tree too — the internal-stage form is driver-neutral and never re-lifts a cross-invocation `FROM`.
    """
    base_df = (es.BASE_DIR / f"Dockerfile.{backend}").read_text()
    lines = base_df.splitlines()
    alias_idx = next(i for i, l in enumerate(lines) if l.startswith("FROM "))
    lines[alias_idx] = f"{lines[alias_idx]} AS llgenie-base"
    combined = "\n".join(lines) + "\n" + derived.replace(f"FROM {base}", "FROM llgenie-base")
    if not combined.endswith("\n"):
        combined += "\n"
    return combined


def build(spec: dict, force: bool = False, push: bool = False) -> int:
    tag = spec["tag"]
    if not force and _available(tag):
        print(f"[engine-image] {tag} available -> no rebuild")
        return 0
    dockerfile = es.REPO_ROOT / spec["dockerfile"]
    if not dockerfile.exists():
        raise SystemExit(f"[engine-image] missing {spec['dockerfile']}; run: make generate-engine-params")
    text = dockerfile.read_text()
    backend = spec.get("backend", "cpu")
    base = es.base_tag(backend)
    from_base = f"FROM {base}" in text
    if from_base:
        if REGISTRY and push:
            # Publishing path: push the base to the registry and address it by the qualified FROM
            # (the builder pulls it from a registry it can reach). build_base publishes it first.
            rc = build_base(backend, force=force, push=push)
            if rc:
                return rc
            text = text.replace(f"FROM {base}", f"FROM {REGISTRY}/{base}")
        else:
            # Verification / local path: the base is built INSIDE this very build so the
            # cache-capable driver never resolves a cross-invocation `FROM <base>` (issue #1753).
            text = _combine_base_stage(backend, text, base)
    params = json.loads((es.REPO_ROOT / spec["params_file"]).read_text())
    variant = {**params["variants"][spec["variant"]], "pinned": params["pinned"], "repo": params["repo"]}
    with tempfile.TemporaryDirectory(prefix="llgenie-ctx-") as ctx:
        c = Path(ctx)
        (c / "Dockerfile").write_text(_no_unpublished_base_ref(text, "build"))
        shutil.copy2(es.CONTAINER_DIR / "entrypoint.sh", c / "entrypoint.sh")
        shutil.copy2(es.REPO_ROOT / "scripts" / "engine_runner.py", c / "engine_runner.py")
        (c / "params.json").write_text(json.dumps(variant, indent=2) + "\n")
        # A cell listed in NO_CACHE_EXPORT cannot afford the container driver's export+load on a
        # hosted runner (issue #1915): its LOCAL build runs on the docker driver instead. A
        # publish build streams straight to the registry and never pays that cost, so it stays
        # on the cache-capable driver.
        # Two ways a local build loses the container driver's export+load: a cell hand-listed with its
        # measured footprint (#1915), or a cell whose base image is an oversized prebuilt one - a base
        # that ships a multi-GB baked tree cannot afford the ~3x local copy on a hosted runner, so the
        # docker driver is chosen from the derived class instead of waiting for a runner the org would
        # have to pay for (issue #6341).
        base = variant.get("base", "")
        no_cache_export = (not push) and ((spec["id"], spec["variant"]) in NO_CACHE_EXPORT
                                         or local_build(base) == "docker")
        # Same rule as the base (issue #2891): the cell cache namespace carries the full
        # tag suffix `<pin8>-<content-hash>-<variant>`, so any base or cell content change
        # (which changes the tag) starts a new namespace; an unchanged replay stays warm.
        rc = _buildx(tag, ctx, push, f"{REGISTRY}/{tag}-buildcache",
                     force=force, no_cache_export=no_cache_export)
    if rc:
        print(f"[engine-image] FAIL build {tag} (exit {rc})")
        return rc
    print(f"[engine-image] built {tag} from {spec['dockerfile']}" + (f" and pushed to {REGISTRY}" if push and REGISTRY else ""))
    return 0


def collect(engine: str, arch: str = "", force: bool = False, push: bool = False) -> int:
    """Build (and, when `push`, publish) EVERY enabled CI cell of an engine as ONE sweep.

    Issue #2259: a cell failure used to abort the sweep, so a params edit that retagged every backend
    left the later cells at the new hash silently unpublished (measured: vllm cuda/rocm 404 for five
    days while cpu carried the new tag). This is the build-and-collect form: every cell is attempted,
    a success is built (and pushed when `push`), a failure is NAMED and does not stop the next cell, and
    the exit is 0 only when every cell succeeded. The caller (a dispatch, a PR trigger) can therefore
    report the sweep as all-green or explicitly partial — never silently.
    """
    rows = matrix(ci=True, engine=engine, arch=arch)
    results: list[tuple[str, str, int]] = []  # (engine, variant, rc)
    for row in rows:
        if row["engine"] == "none":
            continue
        variant = row["variant"]
        engine_id = row["engine"]
        try:
            spec = resolve(engine_id, None, variant)
        except SystemExit as e:  # a disabled/absent cell must not abort the sweep
            results.append((engine_id, variant, 1))
            print(f"[engine-image] FAIL collect {engine_id}/{variant}: {e}", flush=True)
            continue
        rc = build(spec, force=force, push=push)
        results.append((engine_id, variant, rc))
        if not push:
            print(f"[engine-image] collect {engine_id}/{variant}: built rc={rc} "
                  f"(push not set; verifying only)", flush=True)
    ok = [r for r in results if r[2] == 0]
    bad = [r for r in results if r[2] != 0]
    print(f"[engine-image] collect sweep {engine or '*'} arch={arch or '*'}: "
          f"{len(ok)} ok, {len(bad)} failed "
          + (f"; failed: {', '.join(f'{e}/{v}' for e, v, _ in bad)}" if bad else ""))
    for e, v, rc in bad:
        print(f"[engine-image] FAIL collect {e}/{v} (exit {rc}) — not published at the new tag", \
              file=sys.stderr)
    return 0 if not bad else 1


def container_model(model: str, models_dir: Path) -> str:
    """Host path under ~/models -> /models/...; anything else (HF repo id) as is."""
    p = Path(model).expanduser()
    if p.exists():
        try:
            return "/models/" + str(p.resolve().relative_to(models_dir.resolve()))
        except ValueError:
            raise SystemExit(f"[engine-image] model must live under {models_dir} (mounted at /models): {p}")
    return model


def ensure_nvidia_modeset(run_args: list[str]) -> None:
    """Create /dev/nvidia-modeset before CDI injection (issue #157).

    nvidia-container-toolkit's CDI spec stats /dev/nvidia-modeset. The
    nvidia_modeset module can be loaded while that node (195, 254) was never
    created, and docker then refuses `--device nvidia.com/gpu=all`.
    nvidia-modprobe is setuid and creates the node.
    """
    if "nvidia.com/gpu=all" not in run_args or os.path.exists("/dev/nvidia-modeset"):
        return
    modprobe = shutil.which("nvidia-modprobe")
    if modprobe:
        subprocess.run([modprobe, "-c", "0", "-m", "-u"], check=False)  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
    if not os.path.exists("/dev/nvidia-modeset"):
        raise SystemExit(
            "[llgenie] /dev/nvidia-modeset is missing, so NVIDIA CDI cannot inject the GPU.\n"
            "[llgenie] create it with: nvidia-modprobe -m")


def _dump_serve_log(name: str) -> None:
    """Print the engine's OWN serve log and the container's stdout tail after a failed readiness wait.

    `engine_runner.py serve` redirects the engine's real output to `$TMPDIR/engine-runner-serve.log`
    INSIDE the container, so `docker logs` shows only the launcher's banner — a "not ready after Ns"
    failure therefore reads identically to a silent hang (measured: vllm/cpu at 8cb8e6f7, job
    128571645259, 600 s with the banner as the ONLY captured line). The caller removes the container in
    a `finally`, so this is the last moment the evidence exists — a dead engine must print why.
    """
    tail = _sh([RUNTIME, "exec", name, "sh", "-c",
                'tail -c 4000 "${TMPDIR:-/tmp}/engine-runner-serve.log" 2>/dev/null'])
    if tail.stdout.strip():
        print(f"[engine-image] --- {name} in-container serve log (last 4000 bytes) ---", flush=True)
        print(tail.stdout.rstrip(), flush=True)
    else:
        print(f"[engine-image] --- {name} in-container serve log EMPTY/absent "
              f"(no engine output captured) ---", flush=True)
    logs = _sh([RUNTIME, "logs", "--tail", "60", name])
    if logs.stdout.strip():
        print(f"[engine-image] --- {name} docker logs (last 60 lines) ---", flush=True)
        print(logs.stdout.rstrip(), flush=True)


def run(spec: dict, model: str, port: int, name: str, models_dir: Path, wait: float) -> int:
    tag = spec["tag"]
    if not image_exists(tag):
        print(f"[engine-image] {tag} not built; run: make engine-image ENGINE={spec['id']} BACKEND={spec['backend']}")
        return 1
    ensure_nvidia_modeset(spec["run_args"])
    subprocess.run([RUNTIME, "rm", "-f", name], capture_output=True)  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
    tok = hf_auth.hf_token()
    if tok:
        os.environ["HF_TOKEN"] = tok  # docker -e HF_TOKEN reads it; the value stays off argv
    env = ["-e", f"LLGENIE_MODEL={container_model(model, models_dir)}"]
    if spec.get("model_contract") == "pack":
        # A pack model is a DIRECTORY mounted whole; the launch env binds every declared
        # part (issue #2909). Missing parts refuse here, naming each one, before any rm/run.
        env += pack_contract.launch_env(spec, model, models_dir)
    for k in ("HF_TOKEN", "LLGENIE_DRAFTER"):
        if os.environ.get(k):
            env += ["-e", k]  # value passed from the environment, never on the command line
    cmd = [RUNTIME, "run", "-d", "--name", name, "-p", f"127.0.0.1:{port}:{spec['port']}",
           "-v", f"{models_dir}:/models", *spec["run_args"], *env, tag]
    if _sh(cmd).returncode:
        return 1
    base = f"http://127.0.0.1:{port}/v1"
    end = time.time() + wait
    while time.time() < end:
        state = subprocess.run([RUNTIME, "inspect", "-f", "{{.State.Running}}", name],  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
                               capture_output=True, text=True).stdout.strip()
        if state != "true":
            _dump_serve_log(name)
            print(f"[engine-image] FAIL {name} exited")
            return 1
        try:
            ids = [m["id"] for m in json.load(urllib.request.urlopen(base + "/models", timeout=3))["data"]]  # noqa: S310
            print(f"[engine-image] READY {spec['id']}/{spec['backend']}  base_url={base}  model=llm-local  "
                  f"(served ids: {ids})  container={name}")
            return 0
        except Exception:
            time.sleep(2)
    _dump_serve_log(name)
    print(f"[engine-image] FAIL {name} not ready after {wait:.0f}s")
    return 1


# Proves one engine file: it exists, and it answers EVERY flag the engine's manifest documents, plus
# the standard trio (the flags a user actually types), tried one at a time (issue #580).
#
# WHY every flag and not the first: this probe used to `exit 0` on the first flag that answered, so a
# release that dropped `--help` — or a binary that answers `--version` and nothing else — passed the
# bump's CI and broke the first user who typed `-h`. The verdict is now the caller's, one line per
# flag, so a dead flag is visible instead of masked.
#
# A `.py` file is the server itself (exllamav3 server.py) and is run with python3.
# Exit codes: 0 = the file was found and every flag was tried (the verdict is in the LG-FLAG lines),
#             1 = the file is missing.
BINARY_PROBE = """
bin=$1
shift
path=
# Portable timeout: GNU `timeout` (Linux) or coreutils `gtimeout` (macOS), else none.
# Production runs inside a Linux container where `timeout` exists; the host-side
# hermetic test on macOS must still work without it.
TO=
if command -v timeout >/dev/null 2>&1; then TO="timeout 30"
elif command -v gtimeout >/dev/null 2>&1; then TO="gtimeout 30"
fi
if [ -f "$bin" ]; then
  path=$bin
else
  path=$(command -v "$bin" 2>/dev/null || true)
fi
if [ -z "$path" ] || [ ! -f "$path" ]; then
  echo "missing binary file: $bin" >&2
  exit 1
fi
echo "binary file: $path"
i=0
for flag in "$@"; do
  i=$((i+1))
  out="/tmp/llgenie-bin.$i.out"
  if [ "${path##*.}" = py ]; then
    $TO python3 "$path" "$flag" >"$out" 2>&1
  else
    $TO "$path" "$flag" >"$out" 2>&1
  fi
  rc=$?
  # BSD `wc -c` pads its count with spaces ("      12") while GNU does not, so strip them here: a
  # padded count broke the verdict parser on the macOS runner (issue #580, caught by macos / unit).
  bytes=$(wc -c <"$out" 2>/dev/null | tr -d ' ' || true)
  [ -n "$bytes" ] || bytes=0
  # One verdict per flag: the caller decides, this probe never short-circuits.
  echo "LG-FLAG $flag $rc $bytes"
  echo "LG-OUT-BEGIN $flag"
  tail -c 600 "$out" 2>/dev/null || true
  echo "LG-OUT-END $flag"
done
exit 0
"""

#: The flags a user types at an engine binary. Probed ALWAYS, whatever the manifest documents, so the
#: log shows a dead spelling instead of hiding it behind a working sibling (issue #580).
TYPED_FLAGS = ("--version", "-h", "--help", "-V")

#: The spellings that answer the "what version is this" and "show me the flags" questions. A release
#: that drops a whole family is the regression this asserts; an engine that spells one member is fine.
VERSION_FAMILY = ("--version", "-V")
HELP_FAMILY = ("-h", "--help")

# The standard trio a server binary is expected to answer, kept as the fallback for an engine whose
# manifest documents nothing (issue #580). See TYPED_FLAGS for the always-probed set.
FALLBACK_FLAGS = ("--version", "-h", "--help")

#: One verdict line per flag, as BINARY_PROBE prints it. `\s+` on purpose: a platform's own `wc` may
#: pad its count, and a probe whose parser only understands Linux spacing is a green Linux / red macOS.
_LG_FLAG = re.compile(r"^LG-FLAG (\S+)\s+(-?\d+)\s+(\d+)$")
_LG_OUT_BEGIN = re.compile(r"^LG-OUT-BEGIN (\S+)$")
_LG_OUT_END = re.compile(r"^LG-OUT-END (\S+)$")


def parse_probe(text: str) -> dict[str, dict]:
    """{flag: {rc, bytes, output}} from the probe's own per-flag verdict lines (issue #580).

    Pure: the probe's stdout in, a decision-ready mapping out. A flag with no verdict line is absent,
    so "the probe never ran it" can never be read as "it answered".
    """
    verdicts: dict[str, dict] = {}
    lines = (text or "").splitlines()
    i = 0
    while i < len(lines):
        m = _LG_FLAG.match(lines[i])
        if not m:
            i += 1
            continue
        flag, rc, size = m.group(1), int(m.group(2)), int(m.group(3))
        body: list[str] = []
        j = i + 1
        if j < len(lines):
            begin = _LG_OUT_BEGIN.match(lines[j])
            if begin and begin.group(1) == flag:
                j += 1
                while j < len(lines):
                    end = _LG_OUT_END.match(lines[j])
                    if end and end.group(1) == flag:
                        break
                    body.append(lines[j])
                    j += 1
        verdicts[flag] = {"rc": rc, "bytes": size, "output": "\n".join(body).strip()}
        i = j + 1
    return verdicts


def _answered(verdicts: dict[str, dict], flag: str) -> bool:
    """A flag answered when its own invocation exited 0 and printed something."""
    v = verdicts.get(flag)
    return bool(v) and v["rc"] == 0 and v["bytes"] > 0


#: Variants whose CLI cannot answer ANY flag without its device, so on a GPU-less hosted runner the only
#: provable thing is that the file exists. Every entry is a measured cost, not an escape hatch: `decide()`
#: refuses the exemption for any cell that is not listed, and each reason names what the probe actually
#: did (run 40204145334, issue #625). A cell leaves this list when it can answer a flag device-free.
DEVICE_ONLY: dict[tuple[str, str], str] = {
    ("vllm", "cuda"): "#625 `vllm --version/--help/-h/-V` all exit 1, raising in _compute_kwargs",
    ("vllm", "rocm"): "#625 same CLI, same import-time device probe (in _compute_kwargs)",
    ("tensorrt-llm", "cuda"): "#625 `trtllm-serve --help/--version` fail at import (line 1, in <module>)",
    ("mlx", "cuda"): "#625 `mlx_lm.server` imports libcuda.so.1 at import: ImportError without a device",
    ("surogate", "cuda"): "#1962 `surogate --help/--version` import `_surogate` which links libcuda.so.1 at import (ImportError without a device; measured on the surogate:cuda image-build runner, runs first engine-build then test-engine-image) — probe: device, version from the image's detect",
}
def decide(documented: list[str], verdicts: dict[str, dict], policy: str = "flags",
           engine: str = "", variant: str = "") -> dict:
    """The verdict for one engine binary, from the per-flag results (issue #580, tightened by #625).

    Pure, so it can be tested without docker. Rules, in order:

      * EVERY documented flag must answer on its own — one working flag never vouches for a dead one;
      * the help family and the version family must each be answered by one of their spellings, which
        is what survives engines that hyphenate help differently (six of them document `--help` only);
        a `probe: version` CLI (issue #1888) is exempt from the help family because it truthfully has
        no help flag (its help is a separate subcommand) — its version family must still answer;
      * an engine that documents nothing falls back to the trio and needs one answer;
      * **at least one probed flag must exit 0 — always** (issue #625). Until #625 a `probe: device`
        variant whose flags ALL failed was accepted on the promise that `detect` would prove the
        version, so `vllm/cuda`, `vllm/rocm`, `tensorrt-llm/cuda` and `mlx/cuda` were green with every
        probe at exit 1. The exemption is now a NAMED list (`DEVICE_ONLY`), each entry carrying the
        measured reason, and any other cell gets a plain failure.

    Returns {"ok": bool, "failures": [lines], "note": str}.
    """
    failures: list[str] = []
    note = ""

    for flag in documented:
        v = verdicts.get(flag)
        if v is None:
            failures.append(f"{flag}: documented but never probed")
        elif not _answered(verdicts, flag):
            tail = v["output"].splitlines()[-6:]
            failures.append(f"{flag}: documented but did not answer (exit {v['rc']}, "
                            f"{v['bytes']} byte(s) of output)"
                            + ("\n" + "\n".join(tail) if tail else ""))

    probed = [f for f in dict.fromkeys([*documented, *TYPED_FLAGS]) if f in verdicts]
    # A device-policy verdict is only decidable WITH the cell's identity: the exemption is keyed by
    # (engine, variant), so a caller that forgets them would silently get "not exempt" (measured: the
    # engine-build mlx/cuda row, run 40215905868 job 121236921730, failed here while `test_image` passed).
    if policy == "device" and not (engine and variant):
        return {"ok": False,
                "failures": ["decide() was called with policy='device' but no engine/variant: the "
                             "DEVICE_ONLY exemption is keyed by the cell, so the verdict cannot be taken "
                             "(pass engine=<id>, variant=<arch> — issue #625)"],
                "note": note}
    if not any(_answered(verdicts, f) for f in probed):
        # #625: a `probe: device` cell is no longer a blanket pass. Only the cells measured into
        # DEVICE_ONLY may lean on `detect`, and even they must say why in the log.
        exempt = DEVICE_ONLY.get((engine, variant)) if policy == "device" else ""
        if exempt:
            return {"ok": True, "failures": [],
                    "note": f"exempt from the flag rule ({exempt}) -> version comes from the image's "
                            f"entrypoint detect, and the file's presence was checked"}
        if policy == "device":
            failures.append(f"every probed flag failed and {engine}/{variant} is NOT on the "
                            f"device-only exemption list: a binary that cannot answer one flag on "
                            f"this runner proves nothing (add it to DEVICE_ONLY with a reason, or "
                            f"DISABLE the cell — issue #625)")
        elif documented:
            failures.append(f"none of the documented flags answered: {' '.join(documented)}")
        else:
            failures.append(f"the manifest documents no flags and none of the probed flags answered: "
                            f"{' '.join(probed)}")
        return {"ok": False, "failures": failures, "note": note}

    # A family is judged only over the members that were PROBED: `binary_file_works` always probes all
    # of TYPED_FLAGS, so an absent member here is a caller that never ran it — not an engine failing.
    # `probe: version` (issue #1888) is a CLI whose parser has NO help flag at all (its help is a
    # separate subcommand, e.g. tensorfold/cuda at the 1.2.1 pin): the help family is exempt because
    # the binary truthfully has none — the version family must still answer (the binary self-proves).
    help_probed = [f for f in HELP_FAMILY if f in verdicts]
    if policy != "version" and help_probed and not any(_answered(verdicts, f) for f in help_probed):
        failures.append(f"the help family answers to neither {' nor '.join(help_probed)}: a user "
                        "typing either gets nothing")
    # `probe: help` is for a CLI whose parser HAS no version flag at all (argparse-only, e.g.
    # mlx_lm.server): the help family is still required, and the version is proven by the image's
    # own `detect`. Any other policy must answer the version family (issue #580).
    version_probed = [f for f in VERSION_FAMILY if f in verdicts]
    if policy != "help" and version_probed and not any(_answered(verdicts, f) for f in version_probed):
        failures.append(f"the version family answers to neither {' nor '.join(version_probed)}")

    return {"ok": not failures, "failures": failures, "note": note}


def binary_manifest(engine: str, variant: str) -> dict:
    """{binary, flags} for one image, from the committed generated manifest.

    containers/engines/binaries.json is generated with the params and Dockerfiles
    (make generate-engine-params) and is NOT part of the image-tag hash, so the
    probe reads generated files only - never a skill.
    """
    if not BINARIES_FILE.exists():
        raise SystemExit(f"[engine-image] missing {BINARIES_FILE.relative_to(es.REPO_ROOT)}; "
                         f"run: make generate-engine-params")
    engines = json.loads(BINARIES_FILE.read_text()).get("engines") or {}
    entry = (engines.get(engine) or {}).get(variant)
    if not entry:
        raise SystemExit(f"[engine-image] {engine}/{variant} has no entry in "
                         f"containers/engines/binaries.json; run: make generate-engine-params")
    return entry


def variant_binary(spec: dict) -> str:
    """The engine file for this image. Same path the image was built to contain."""
    return str(binary_manifest(spec["id"], spec["variant"]).get("binary") or "")


def variant_flags(spec: dict) -> list[str]:
    """The version/help flags this engine's own binary documents (issue #204)."""
    return [str(f) for f in (binary_manifest(spec["id"], spec["variant"]).get("flags") or [])]


def binary_file_works(spec: dict) -> int:
    """The image contains the engine file, and that file answers the flags a user types.

    Runs inside the built image. A name on PATH is resolved to its file first, so a missing file is
    not hidden by a later Python import. EVERY flag the manifest documents must answer, and EACH of
    the flags a user types (`--version`, `-h`, `--help`, `-V`) is executed, so a dead spelling is
    named instead of masked by a working one (issue #580).

    A variant whose CLI initialises its device at startup (`probe: device`, e.g. vllm cuda/rocm,
    CI #106) must still CONTAIN the file; there the version proof is the image's own `detect`, which
    `test_image` runs next.
    """
    tag = spec["tag"]
    entry = binary_manifest(spec["id"], spec["variant"])
    binary = str(entry.get("binary") or "")
    if not binary:
        print(f"[engine-image] FAIL {tag}: binaries.json has no binary for "
              f"{spec['id']}/{spec['variant']}")
        return 1
    documented = [str(f) for f in (entry.get("flags") or [])]
    policy = str(entry.get("probe") or "flags")
    # The documented flags first, then whatever a user types that was not already covered.
    flags = [*documented, *[f for f in TYPED_FLAGS if f not in documented]]
    if not documented:
        flags = [*FALLBACK_FLAGS, *[f for f in TYPED_FLAGS if f not in FALLBACK_FLAGS]]
    r = subprocess.run(  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
        [RUNTIME, "run", "--rm", "--entrypoint", "bash", tag, "-c", BINARY_PROBE,
         "llgenie-binary", binary, *flags],
        capture_output=True, text=True)
    out = (r.stdout or "").strip()
    if r.returncode != 0:
        # The probe's only non-zero exit is "the binary file is missing" (issue #580 keeps the exit
        # contract); nothing to parse.
        print(f"[engine-image] FAIL {tag}: {binary} probed non-zero ({r.returncode})")
        print(((r.stdout or "") + (r.stderr or "")).strip()[-2000:])
        return 1
    verdicts = parse_probe(out)
    verdict = decide(documented, verdicts, policy, engine=spec["id"], variant=spec["variant"])
    print(f"[engine-image] {spec['id']}/{spec['variant']} binary {binary} "
          f"(documented: {' '.join(documented) or 'none'}, policy: {policy}, "
          f"probed: {' '.join(flags)})")
    for flag in flags:
        v = verdicts.get(flag)
        if v is None:
            continue
        state = "answers" if _answered(verdicts, flag) else f"NO ANSWER (exit {v['rc']})"
        print(f"[engine-image]   {flag}: {state}"
              + (f" -> {v['output'].splitlines()[0][:120]}" if v["output"] else ""))
    if verdict["note"]:
        print(f"[engine-image] {spec['id']}/{spec['variant']}: {binary} IS in the image but "
              f"{verdict['note']}")
    if verdict["ok"]:
        return 0
    print(f"[engine-image] FAIL {spec['id']}/{spec['variant']} binary {binary}: "
          f"{len(verdict['failures'])} flag problem(s)")
    for line in verdict["failures"]:
        print(f"[engine-image]   - {line}")
    return 1


VERSION_TOKEN = re.compile(r"\b\d+\.\d+\.\d+\b")
PIN_TOKEN = re.compile(r"\bpin\s+([0-9a-f]{7,40})\b", re.I)
#: `0.00.000.272 I srv  llama_server: initializing ...` — a TIMESTAMPED LOG line, not a version. One fork
#: printed exactly this for `--version` and the gate accepted it (issue #625).
LOG_STAMP = re.compile(r"\b\d+\.\d+\.\d+(?:\.\d+)?\s+I\s+srv\b")


def version_proof(text: str) -> str:
    """The version a `detect` line proves, or "" when the line proves none (issue #625).

    Accepted shapes: a semver (`0.5.21`, `0.32.0+cpu`, `0.7.0-dev`), or `pin <sha7+>` for an engine whose
    upstream prints no version at all (the image's build identity is then the pinned commit). A timestamped
    server log line (`0.00.000.272 I srv …`) is ignored — it is noise some CLIs print around the version — and
    the placeholder `0.0.0` that a wheel can report when its packaging metadata is missing is refused.
    """
    text = text or ""
    pin = PIN_TOKEN.search(text)
    if pin:
        return f"pin {pin.group(1)}"
    # A stamp is IGNORED, not fatal: `llama-server --version` on the laurentzuijdwijk fork prints
    # `0.00.000.331 I srv  llama_server: initializing ...` and then `version: 0.5.0-dev (build 11364,
    # commit 3c75be02f)` — the stamp is noise on the same output, and the version is real (measured on the
    # published cpu image). Rejecting the whole text threw that version away.
    text = LOG_STAMP.sub(" ", text)
    for m in VERSION_TOKEN.finditer(text):
        token = m.group(0)
        if token == "0.0.0":
            continue
        return token
    return ""


def test_image(spec: dict) -> int:
    """GPU images on GPU-less runners: the engine file exists and accepts
    --version or -h, `entrypoint.sh detect` prints a version, and
    `entrypoint.sh info` reports port 11434 and model llm-local."""
    tag = spec["tag"]
    if not _available(tag):
        print(f"[engine-image] {tag} not built")
        return 1
    rc = 0
    if binary_file_works(spec) != 0:
        rc = 1
    for cmd in (["info"], ["detect"]):
        r = subprocess.run([RUNTIME, "run", "--rm", tag, *cmd], capture_output=True, text=True)  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
        print(f"[engine-image] {spec['id']}/{spec['variant']} entrypoint {cmd[0]}: "
              f"{(r.stdout or r.stderr).strip().splitlines()[-1:] or ['']}")
        if cmd == ["info"] and ("port=11434" not in r.stdout or "model=llm-local" not in r.stdout):
            rc = 1
        if cmd == ["detect"]:
            seen = (r.stdout or "") + (r.stderr or "")
            proof = version_proof(seen)
            if r.returncode != 0 or not proof:
                # #625: a `detect` line must prove a version (semver, or `pin <sha>`), not merely
                # contain digits — `0.00.000.272 I srv ...` and `0.0.0` used to pass this.
                why = (f"exit {r.returncode}" if r.returncode != 0
                       else f"no version in {seen.strip().splitlines()[-1:] or ['']!r}")
                print(f"[engine-image] FAIL {spec['id']}/{spec['variant']}: entrypoint detect proves no "
                      f"version ({why}); a log line or `0.0.0` is not a version")
                print(r.stdout[-2000:], r.stderr[-2000:])
                rc = 1
    print(f"[engine-image] {'OK' if rc == 0 else 'FAIL'} image test {tag}")
    return rc


def engine_latest_variant(spec: dict) -> str:
    """The ONE variant of an engine that also carries the moving `:latest` tag (issue #638).

    `cpu` when the engine has one — it runs on any host and needs no GPU — otherwise the first
    variant the committed params declare (sorted, so the answer never depends on dict order).
    Exactly one variant per engine, so parallel publishing rows cannot race to point `:latest`
    at a different backend.
    """
    path = es.REPO_ROOT / spec["params_file"] if spec.get("params_file") else None
    if not path or not path.exists():
        return spec["variant"]
    variants = sorted(json.loads(path.read_text())["variants"])
    if not variants:  # a params file with no variants cannot happen; be loud rather than guess
        raise SystemExit(f"[engine-image] {spec['id']}: params declare no variants")
    return "cpu" if "cpu" in variants else variants[0]


def publish_refs(spec: dict) -> list[str]:
    """Every registry ref one built image is published under (issue #638).

    Three names, in this order: the immutable HASH tag (`<sha8>-<hash>-<variant>`), the moving
    per-arch tag (`:<variant>`), and — for the engine's canonical variant only — `:latest`.
    """
    name = spec["tag"].split(":")[0]
    refs = [f"{REGISTRY}/{spec['tag']}", f"{REGISTRY}/{name}:{spec['variant']}"]
    if spec["variant"] == engine_latest_variant(spec):
        refs.append(f"{REGISTRY}/{name}:latest")
    return refs


def push(spec: dict, moving: bool = True) -> int:
    """Push a built image to GHCR only after its binary reports a version.

    The CI matrix tests the image first (`make test-engine-stage`). This runs
    that same version check again and does not tag or push when it fails, so a
    matrix row whose binary is missing is not published.

    issue #178: a PR-scoped producer run passes `moving=False`. It then publishes
    ONLY the unique pinned tag and never touches the moving refs (`:<arch>`,
    `:latest`): the run on `main` is the one that moves them, so a PR whose pin is
    not merged yet cannot repoint an alias out from under the published main pin.
    """
    if not REGISTRY:
        print("[engine-image] LLGENIE_REGISTRY not set; nothing to push")
        return 1
    tag = spec["tag"]
    if not image_exists(tag):
        print(f"[engine-image] {tag} not built locally; build + test it first")
        return 1
    if test_image(spec) != 0:
        print(f"[engine-image] FAIL {tag}: engine binary file missing or did not accept --version or -h; not pushing")
        return 1
    refs = publish_refs(spec)
    if not moving:
        skipped = ", ".join(refs[1:])
        refs = refs[:1]
        print(f"[engine-image] note: PR-scoped publish (issue #178): {skipped} are NOT moved by a "
              "PR build; only the run on main moves them once this pin is merged", flush=True)
    for r in refs:
        if _sh([RUNTIME, "tag", tag, r]).returncode:
            print(f"[engine-image] FAIL tag {r}")
            return 1
        pushed = _sh([RUNTIME, "push", r], capture_output=True, text=True)
        out = f"{getattr(pushed, 'stdout', '') or ''}{getattr(pushed, 'stderr', '') or ''}".strip()
        if out:
            print(out)
        if pushed.returncode:
            if _denied_write(out):
                # A `pull_request` run's token is scoped to the BASE repository: GitHub grants a
                # same-repo head write access to this org's packages and refuses a FORK head
                # outright. That is a permission no fork PR can be given, not a defect in the
                # change, and the image was already built and tested here — so the run SKIPS the
                # publish, loudly (a warning annotation naming the ref and the issue), and the
                # image is published by the run that lands the change (issue #155).
                print(f"::warning title=publish skipped::[engine-image] SKIP publish {r}: this run's "
                      f"pull_request token cannot write {REGISTRY} (a fork head is read-only, issue "
                      f"#155); the image was built and tested, and is published by the run that "
                      f"lands the change")
                print(f"[engine-image] SKIP publish {r}: pull_request token cannot write {REGISTRY} "
                      f"(issue #155)")
                return 0
            print(f"[engine-image] FAIL push {r}")
            return 1
        print(f"[engine-image] pushed {r}")
    return 0


#: What a registry answers when the token is authenticated but not allowed to write the package.
#: Measured on PR #651 (fork head, run 40339517705), both engine-image jobs: exactly the first line.
WRITE_DENIED = (
    "denied: installation not allowed to write organization package",
    "denied: permission_denied",
    "authorization failed: granted scopes",
    "denied: requested access to the resource is denied",
)


def _denied_write(output: str) -> bool:
    """True when a registry REFUSED a write this run's token could never be given (issue #155).

    Only inside a `pull_request` run: a push run's token can write, so a denial there is a real
    failure and must stay one. The message is what makes it a permission rather than a defect —
    a network error, a missing repo or a bad tag never says `denied: installation …`.
    """
    import os

    if os.environ.get("GITHUB_EVENT_NAME") != "pull_request":
        return False
    lowered = (output or "").lower()
    return any(marker in lowered for marker in WRITE_DENIED)


def _have_runtime() -> bool:
    """True when the container runtime is installed. A function so tests can replace it."""
    import shutil
    return shutil.which(RUNTIME) is not None


def _digest(ref: str, attempts: int = 4) -> str:
    """Manifest digest of a registry ref, "" when it does not exist. GHCR manifest
    lookups intermittently time out (seen: freetoken:rocm empty after 60 s while the
    tag existed with the right digest), so a failed lookup is retried with backoff.
    Docker is used when it is installed; otherwise the registry HTTP API, so a host
    with no container engine (the macOS unit job) can still read a published digest."""
    import shutil
    for i in range(attempts):
        if _have_runtime():
            r = _sh([RUNTIME, "buildx", "imagetools", "inspect", ref, "--format", "{{json .Manifest.Digest}}"],
                    capture_output=True, text=True)
            d = r.stdout.strip().strip('"') if r.returncode == 0 else ""
            err = (getattr(r, "stderr", "") or "").strip()[-200:]
        else:
            d, err = _digest_http(ref)
        if d:
            return d
        if i + 1 < attempts:
            print(f"[engine-image] digest lookup for {ref} failed (attempt {i + 1}/{attempts}): "
                  f"{err}; retrying", flush=True)
            time.sleep(5 * (i + 1))
    return ""


MANIFEST_UNKNOWN = "manifest unknown"
UNREACHABLE = "registry unreachable"


def _classify_lookup_error(exc: Exception) -> str:
    """Why a manifest lookup failed, in the vocabulary the gates act on (issue #5014).

    A 404 the registry answered is definitive: the tag has no manifest. Anything else
    — a dropped connection, a failed token fetch, a 5xx, a timeout — says the registry
    could not be reached, which proves nothing about the tag. Conflating the two is
    what red the fleet gate for tags that resolve a manifest (run 46931005969).
    """
    code = getattr(exc, "code", None)
    if code == 404:
        return f"{MANIFEST_UNKNOWN} (registry answered 404)"
    if code is not None:
        return f"{UNREACHABLE}: HTTP {code}"
    return f"{UNREACHABLE}: {exc}"[:200]


def registry_unreachable(reason: str) -> bool:
    """True when a probe failure means the registry never answered — not a publish gap."""
    return (reason or "").startswith(UNREACHABLE)


def _digest_http(ref: str) -> tuple:
    """Digest of a registry ref via the registry HTTP API. ("", reason) on failure.

    The reason is classified (issue #5014): `manifest unknown` only when the registry
    answered 404, `registry unreachable: <error>` when the request itself failed.
    """
    import urllib.request
    host, _, rest = ref.partition("/")
    name, _, tag = rest.rpartition(":")
    try:
        tok = urllib.request.urlopen(
            f"https://{host}/token?service={host}&scope=repository:{name}:pull", timeout=30).read()
        token = json.loads(tok)["token"]
    except Exception as e:  # noqa: BLE001 - no token means the registry is unreachable
        return "", _classify_lookup_error(e)
    url = f"https://{host}/v2/{name}/manifests/{tag}"
    req = urllib.request.Request(url, method="HEAD", headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.oci.image.index.v1+json, "
                  "application/vnd.docker.distribution.manifest.list.v2+json, "
                  "application/vnd.oci.image.manifest.v1+json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.headers.get("Docker-Content-Digest", ""), ""
    except Exception as e:  # noqa: BLE001 - classified below, never a bare exception text
        return "", _classify_lookup_error(e)


def _probe_defaults() -> tuple:
    """(attempts, backoff) for a manifest probe, tunable from the environment (#5014).

    The registry probe retries a transport failure 3 times with 2 s, 4 s backoff. CI can
    shorten the wait; a malformed value falls back to the measured default rather than
    silently disabling the retry (issue #2973's patience-parse precedent).
    """
    try:
        attempts = max(1, int(os.environ.get("ENGINE_PROBE_ATTEMPTS", "3")))
    except ValueError:
        print(f"[engine-image] ENGINE_PROBE_ATTEMPTS={os.environ.get('ENGINE_PROBE_ATTEMPTS')!r} "
              "is not an integer; using 3 (issue #5014)", file=sys.stderr)
        attempts = 3
    try:
        backoff = max(0.0, float(os.environ.get("ENGINE_PROBE_BACKOFF", "2.0")))
    except ValueError:
        print(f"[engine-image] ENGINE_PROBE_BACKOFF={os.environ.get('ENGINE_PROBE_BACKOFF')!r} "
              "is not a number; using 2.0 (issue #5014)", file=sys.stderr)
        backoff = 2.0
    return attempts, backoff


def probe_digest(ref: str, attempts: int | None = None, backoff: float | None = None,
                 sleep=time.sleep, digest=None) -> tuple:
    """Digest of `ref`, retrying a registry that could not be reached (issue #5014).

    A 404 is definitive and returned at once; a transport failure is retried `attempts`
    times with `backoff * n` seconds between tries, because a dropped connection is not
    evidence that a published tag is missing. Returns (digest, reason) with reason ""
    when resolved, and the last failure's reason when not.
    """
    probe = digest if digest is not None else _digest_http
    default_attempts, default_backoff = _probe_defaults()
    attempts = default_attempts if attempts is None else attempts
    backoff = default_backoff if backoff is None else backoff
    reason = ""
    tries = max(1, int(attempts))
    for attempt in range(1, tries + 1):
        d, reason = probe(ref)
        if d or not registry_unreachable(reason):
            return d, reason
        if attempt < tries:
            print(f"[engine-image] {ref}: manifest lookup failed ({reason}), "
                  f"attempt {attempt}/{tries}; retrying", flush=True)
            sleep(backoff * attempt)
    return "", reason


def pull_published(spec: dict, moving_check: bool = True) -> str:
    """Pull the image AS PUBLISHED (issue #102): drop any local copy first, pull the
    pinned tag from the registry, and check it has the same digest as the moving
    :<arch> tag. Returns the local tag, or "" on failure. Never builds.

    issue #178: a PR-scoped producer run passes `moving_check=False`. The pull then
    verifies the pinned tag ALONE — the moving alias it would compare against is not
    owned by main until the main-scope run moves it, so requiring the equality mid-wave
    measures another PR's pin instead of this one.
    """
    if not REGISTRY:
        print("[engine-image] LLGENIE_REGISTRY not set; nothing published to test")
        return ""
    tag = spec["tag"]
    ref = f"{REGISTRY}/{tag}"
    _sh([RUNTIME, "rmi", "-f", tag, ref], capture_output=True)  # no local build may be used
    pulled = False
    for i in range(6):
        if _sh([RUNTIME, "pull", ref]).returncode == 0:
            pulled = True
            break
        # A push run publishes this tag from a parallel engine-image job. That job
        # can still be pushing when install starts, so a missing tag is retried.
        if i + 1 < 6:
            print(f"[engine-image] {ref} not published yet (attempt {i + 1}/6); retrying", flush=True)
            time.sleep(20 * (i + 1))
    if not pulled:
        print(f"[engine-image] FAIL {ref} is not published")
        return ""
    d_ref = _digest(ref)
    moving = publish_refs(spec)[1:]  # :<arch>, and :latest for the engine's canonical variant
    if not d_ref:
        print(f"[engine-image] FAIL {ref} has no digest")
        return ""
    for m in moving if moving_check else []:
        d = _digest(m)
        if not d and m.endswith(":latest"):
            # Rollout (issue #638): `:latest` only exists once a run has published that engine.
            # A missing one is not a drifted one — the next run that rebuilds the cell creates it.
            print(f"[engine-image] note: {m} not published yet (the next publishing run creates it)")
            continue
        if d != d_ref:
            print(f"[engine-image] FAIL digest mismatch: {ref}={d_ref} {m}={d or '?'}")
            return ""
    if not moving_check:
        print(f"[engine-image] note: PR-scoped published pull (issue #178): {ref} is measured alone; "
              "the moving refs are verified by the main-scope run that moves them", flush=True)
    _sh([RUNTIME, "tag", ref, tag], check=True)
    print(f"[engine-image] pulled published {ref} ({d_ref})"
          + (f", same digest as {', '.join(moving)}" if moving_check
             else ", moving refs skipped (PR scope, issue #178)"))
    return tag


def container_name(spec: dict) -> str:
    return f"llgenie-{spec['id'].replace('.', '-')}-{spec['backend']}"


# CI builds these variants of every engine (in parallel, one job each). The
# full per-arch list stays buildable on demand with make build-engine ARCH=.
CI_VARIANTS = ("cpu", "cuda", "rocm", "vulkan")   # one image per backend (fat GPU arch lists)
# Engines whose DEFAULT whole-set sweep (ARCH= empty) builds CPU only: the GPU cell
# does not fit the standard runner, so it must not be in the default build-engine
# pipeline — a GPU vllm image is built only when ARCH=cuda / ARCH=rocm is explicit
# (issue #1836; owner directive 2026-11-06: vllm rocm/cuda "not part of the default
# build engine pipeline"). cuda OOMs on the 16 GiB runner (run 42176975953, exit 143),
# rocm runs ~4 h and is wall-cancelled (run 42159549121).
DEFAULT_CPU_ONLY = {"vllm"}
# Engine x arch images that are NOT built, published, installed or tested until
# their tracking issue is fixed (CI run 37398159369 on PR #101). The single
# source of truth: `matrix(ci=True)` drops them, make install never pulls them
# (cpu fallback when the engine has one), llgenie never offers them.
DISABLED = {
    ("llama.cpp-laurentzuijdwijk", "cuda"): "#103 build-time --help needs libcuda.so.1",
    ("exllamav3-rocm", "rocm"): "#103 cuda_shim needs torch >= 2.13 ROCm headers",
    # Prism's CUDA cell is RE-DISABLED: the served-verify sweep (engine-build arch=cuda push=false,
    # run 40979496349) built every cuda cell and llama.cpp-prism-cuda was the sole red — 'error while
    # loading shared libraries: libcuda.so.1: cannot open shared object file' at `make build-engine`
    # on the GPU-less build host, the #103 blocker. An unbuildable cell enabled would red every later
    # PR's matrix, so the cell stays off until #103 is fixed; the launcher falls back to the prism cpu
    # image on a cuda host, which the same sweep verified green.
    ("llama.cpp-prism", "cuda"): "#103 build-time --help needs libcuda.so.1 (served-verify run 40979496349)",
    ("llama.cpp-prism", "rocm"): "#103 fat ROCm build runs > 50 min on hosted runners, and no AMD "
                                 "host has verified the result yet",
}


# Engines whose GPU images (cuda/rocm/vulkan) fall back to CPU when started
# without GPU devices, so the published-image test can chat with them on a
# GPU-less hosted runner. The other GPU engines (vLLM, SGLang, TensorRT-LLM,
# FreeToken, mlx[cuda], TensorFold) refuse to start without a GPU (CI run
# 37407553595: "No HIP GPUs", "only 0 device(s) visible", libcuda.so.1): their
# published GPU images get the version test, their cpu images the chat test.
CPU_FALLBACK = {"llama.cpp", "llama.cpp-prism", "llama.cpp-laurentzuijdwijk", "ollama"}


def chat_testable(engine: str, variant: str) -> bool:
    """Can the published image answer "hi" on a GPU-less runner?"""
    return variant == "cpu" or engine in CPU_FALLBACK


def disabled(engine: str, variant: str) -> str:
    """The tracking reason when this engine x arch image is disabled, else ''."""
    return DISABLED.get((engine, variant), "")
SMOKE_SKIP = {"tensorrt-llm", "sglang", "tensorfold", "freetoken"}  # cuda-only servers, no cpu smoke

# Cells whose LOCAL build must not use buildx's docker-container driver (issue #1915).
#
# The docker-container driver's local path (`--load`) writes the whole image as a tar and then
# unpacks it into dockerd ON TOP of the builder's own content store — about 3x the unpacked
# image. A GitHub-hosted runner offers ~107 GiB free, so a cell whose unpacked image is ~35 GiB
# dies ENOSPC mid-load even though the build itself succeeded and the same image pushes fine.
# These cells build on the `default` (docker) driver, which builds straight into the daemon
# (no tar, no second copy); they lose the registry-cache read/write on that path only.
#
# Keyed (engine id, variant) exactly like DISABLED. Add a cell here only with its MEASURED
# footprint, never a guess.
NO_CACHE_EXPORT = {
    ("freetoken", "rocm"): (
        "16.10 GiB compressed / ~35 GiB unpacked (rocm/pytorch 7.2.4 base + the torch rocm wheel's "
        "hipblaslt and aotriton trees); the container driver's export+load needs ~3x that and hit "
        "`no space left on device` with 107 GiB free (runs 42326740375 and 41971301136), while the "
        "same cell on the docker driver went green with 104 GiB free (run 41957934540)"
    ),
    ("vllm", "rocm"): (
        "31.3 GiB compressed / ~60+ GiB unpacked (AMD rocm/vllm rocm10.1.0 base 22.8 GiB pytorch/ROCm "
        "layer) — the container driver's export+load (~3x) hit `no space left on device` with 106 GiB "
        "free (run 42531128064), while the build itself succeeded; same cell on the docker driver "
        "builds straight into the daemon."
    ),
}


def _bytes_at(ref: str, rel: str, root) -> bytes | None:
    p = subprocess.run(["git", "show", f"{ref}:{rel}"], capture_output=True, cwd=root)  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
    return None if p.returncode != 0 else p.stdout


def _tag_at(ref: str, engine: str, variant: str, root=None) -> str:
    """The image tag `<ref>` would publish for this engine x arch, or '' when the
    params file does not exist there or has no such variant.

    The bytes are the same ones `_current_tag` hashes, read from `<ref>` with
    `git show` instead of from the working tree (which holds the new pin).
    """
    root = root or es.REPO_ROOT
    raw = _bytes_at(ref, f"containers/engines/params/{engine}.json", root)
    if raw is None:
        return ""
    try:
        old = json.loads(raw)
    except json.JSONDecodeError:
        return ""
    if variant not in old.get("variants", {}):
        return ""
    dockerfile = _bytes_at(ref, f"containers/engines/dockerfiles/{engine}/Dockerfile.{variant}", root)
    entry = _bytes_at(ref, "containers/engines/entrypoint.sh", root)
    runner = _bytes_at(ref, "scripts/engine_runner.py", root)
    if None in (dockerfile, entry, runner):
        return ""
    inputs = es._image_inputs(old, variant, dockerfile=dockerfile, entrypoint=entry, runner=runner)
    digest = hashlib.sha256(inputs).hexdigest()[:8]
    return f"llgenie/{engine.replace('.', '-')}:{str(old['pinned'])[:8]}-{digest}-{variant}"


def _current_tag(params: dict, variant: str, root=None) -> str:
    """The tag HEAD publishes for this engine x arch — the very tag `make install`
    pulls. Same digest function as `engine_skills.image_spec`, so the matrix can
    never skip an image the install path then asks GHCR for."""
    digest = hashlib.sha256(es._image_inputs(params, variant, root)).hexdigest()[:8]
    return f"llgenie/{params['id'].replace('.', '-')}:{str(params['pinned'])[:8]}-{digest}-{variant}"


#: Runner labels the lane has PROVEN available (issue #6341). The dispatched workflow writes the
#: org's runner list into this env var before building the matrix; an unproven label is never used.
RUNNER_LABELS = [x for x in os.environ.get("LLGENIE_RUNNER_LABELS", "").split(",") if x]

def matrix(ci: bool = False, changed: str = "", params_dir=None,
           engine: str = "", arch: str = "") -> list[dict]:
    out = []
    params_dir = params_dir or es.PARAMS_DIR
    # params live in <repo>/containers/engines/params: the repo root is two levels
    # above that dir, and every hashed path is relative to it.
    root = params_dir.parents[2]
    engine_seen = False  # an explicit --engine matched a committed params id at all (#2561)
    engine_variants: list[str] = []
    for path in sorted(params_dir.glob("*.json")):
        params = json.loads(path.read_text())
        if engine and params["id"] != engine:
            continue
        if engine:
            engine_seen = True
            engine_variants = sorted(params["variants"])
        for key, v in params["variants"].items():
            if arch and key != arch:
                continue
            # Default whole-set sweep: engines in DEFAULT_CPU_ONLY build their cpu
            # cell only — a GPU cell that does not fit the runner (vllm cuda/rocm)
            # is intentionally NOT part of the default build-engine pipeline
            # (issue #1836). An explicit ARCH=cuda/rocm still builds exactly that
            # variant because the `arch and key != arch` branch above already
            # narrowed `key` to the requested arch.
            if not arch and params["id"] in DEFAULT_CPU_ONLY and key != "cpu":
                continue
            if ci and (key not in CI_VARIANTS or disabled(params["id"], key)):
                continue
            if changed and _tag_at(changed, params["id"], key, root) == _current_tag(params, key, root):
                continue  # the published tag already is this image
            serve = key == "cpu" and params["id"] not in SMOKE_SKIP
            # Issue #6341: the cell's disk floor and the runner it lands on come from the base image
            # it pulls, not from a single flat number shared by every cell.
            headroom = {"floor_gb": disk_floor(v.get("base", "")),
                        "runner": runner_label(v.get("base", ""), RUNNER_LABELS)}
            out.append({"engine": params["id"], "backend": v["backend"], "variant": key,
                        "smoke": serve, "test": "serve" if serve else "detect",
                        "chat": "yes" if chat_testable(params["id"], key) else "",
                        "floor_gb": headroom["floor_gb"], "runner": headroom["runner"]})
    if not out:
        if engine or arch:
            # Issue #2561: an EXPLICIT selection that resolves to nothing is a name error,
            # not a no-op. The nine `engine-build-none-none` green runs at aa700cf27 came
            # from a ghcr package name (`llama-cpp`, dots replaced) reaching this call as an
            # "engine" — the placeholder below made that a success. A scoped dispatch must
            # build the cell it names or die here, at the matrix step, in seconds.
            if engine and not engine_seen:
                raise SystemExit(
                    f"engine-build matrix: no committed engine id {engine!r}; ids are the "
                    f"params ids under containers/engines/params/ — a ghcr package name "
                    f"(dots replaced) is not an engine id")
            raise SystemExit(
                f"engine-build matrix: engine={engine!r} arch={arch!r} resolves to no "
                f"committed cell"
                + (f" (engine {engine!r} committed variants: {', '.join(engine_variants)})"
                   if engine else ""))
        # GitHub fails a workflow whose matrix include list is empty BEFORE the
        # job's if: is evaluated (run 38105450418). One placeholder row keeps the
        # matrix legal; ci.yml skips engine == none and builds nothing. This
        # unscoped no-op (--changed nothing moved, whole-fleet) is the ONLY way
        # the none row is ever produced (#2561).
        out.append({"engine": "none", "backend": "cpu", "variant": "none",
                    "smoke": False, "test": "detect", "chat": ""})
    return out


def ci_status(run: str = "", watch: bool = False, interval: int = 60) -> int:
    """Summarise the CI engine-image jobs (gh CLI) for the current branch."""
    branch = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True,  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
                            text=True, cwd=es.REPO_ROOT).stdout.strip()
    while True:
        rid = run or subprocess.run(  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
            ["gh", "run", "list", "--branch", branch, "--workflow", "CI", "--limit", "1",
             "--json", "databaseId", "-q", ".[0].databaseId"], capture_output=True, text=True).stdout.strip()
        if not rid:
            print(f"[ci-engine-images] no CI run for branch {branch}")
            return 1
        data = json.loads(subprocess.run(["gh", "run", "view", rid, "--json", "jobs,status,conclusion,url"],  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
                                         capture_output=True, text=True, check=True).stdout)
        jobs = [j for j in data["jobs"] if j["name"].startswith("engine-image-")]
        counts: dict = {}
        for j in jobs:
            state = j["conclusion"] or j["status"]
            counts[state] = counts.get(state, 0) + 1
        print(f"[ci-engine-images] run {rid} ({data['status']}) {data['url']}")
        print("  " + "  ".join(f"{k}={v}" for k, v in sorted(counts.items())) + f"  total={len(jobs)}")
        for j in sorted(jobs, key=lambda j: j["name"]):
            if (j["conclusion"] or "") not in ("success", "skipped"):
                print(f"  {j['conclusion'] or j['status']:12} {j['name']}")
        if not watch or data["status"] == "completed":
            return 0 if all((j["conclusion"] or "") in ("success", "skipped") for j in jobs) and jobs else 1
        time.sleep(interval)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="llgenie engine images")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("build", "run", "tag", "stop", "test-image", "push", "pull-published"):
        p = sub.add_parser(n)
        p.add_argument("engine")
        p.add_argument("--backend", choices=es.CONTAINER_BACKENDS, default=None)
        p.add_argument("--variant", default=None, help="cpu | cuda | rocm | vulkan (one image per backend)")
        if n == "build":
            p.add_argument("--force", action="store_true")
            p.add_argument("--push", action="store_true")
        if n == "run":
            p.add_argument("--model", required=True)
            p.add_argument("--port", type=int, default=11434)
            p.add_argument("--name", default="")
            p.add_argument("--models-dir", default=str(Path.home() / "models"))
            p.add_argument("--wait", type=float, default=900)
        if n in ("push", "pull-published"):
            # issue #178: PR-scoped producer runs publish/measure the unique pin only;
            # the moving refs (:<arch>, :latest) belong to the run on main.
            p.add_argument("--no-moving", action="store_true",
                           help="do not move (push) or require (pull) the :<arch>/:latest tags")
    cs = sub.add_parser("ci-status")
    cs.add_argument("--run", default="")
    cs.add_argument("--watch", action="store_true")
    bb = sub.add_parser("build-base")
    bb.add_argument("backend", choices=es.CONTAINER_BACKENDS)
    bb.add_argument("--force", action="store_true")
    bb.add_argument("--push", action="store_true")
    sub.add_parser("ensure-env", help="report whether the container runtime answers; never starts Colima")
    m = sub.add_parser("matrix")
    m.add_argument("--json", action="store_true")
    m.add_argument("--ci", action="store_true", help="only the variants CI builds")
    m.add_argument("--changed", default="", help="ref: only images whose tag differs from it")
    m.add_argument("--engine", default="", help="only this engine id (the dispatched sweep)")
    m.add_argument("--arch", default="", help="only this backend/variant")
    c = sub.add_parser("collect", help="build (and publish with --push) EVERY cell of one engine as "
                                       "one sweep: success is built, failure named, nothing aborts the "
                                       "rest (#2259)")
    c.add_argument("--engine", default="", help="engine id; empty = every engine (a full fleet sweep)")
    c.add_argument("--arch", default="", help="one backend (cpu|cuda|rocm|vulkan); empty = all variants")
    c.add_argument("--force", action="store_true")
    c.add_argument("--push", action="store_true")
    a = ap.parse_args(argv)

    if a.cmd == "build-base":
        return build_base(a.backend, a.force, a.push)
    if a.cmd == "ci-status":
        return ci_status(a.run, a.watch)
    if a.cmd == "ensure-env":
        return 0 if ensure_container_env() else 1
    if a.cmd == "matrix":
        rows = matrix(a.ci, a.changed, engine=a.engine, arch=a.arch)
        print(json.dumps({"include": rows}) if a.json else
              "\n".join(f"{r['engine']:28} {r['variant']:18} {'smoke' if r['smoke'] else ''}" for r in rows))
        return 0
    if a.cmd == "collect":
        return collect(a.engine, a.arch, a.force, a.push)
    spec = resolve(a.engine, a.backend, a.variant)
    if a.cmd == "tag":
        print(spec["tag"])
        return 0
    if a.cmd == "build":
        return build(spec, a.force, a.push)
    if a.cmd == "pull-published":
        return 0 if pull_published(spec, moving_check=not a.no_moving) else 1
    if a.cmd == "push":
        return push(spec, moving=not a.no_moving)
    if a.cmd == "test-image":
        return test_image(spec)
    if a.cmd == "stop":
        return subprocess.run([RUNTIME, "rm", "-f", container_name(spec)]).returncode  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
    name = a.name or container_name(spec)
    return run(spec, a.model, a.port, name, Path(a.models_dir).expanduser(), a.wait)


if __name__ == "__main__":
    sys.exit(main())
