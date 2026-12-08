"""CI images on GHCR (issue #117): the test image and the OpenSpec CLI image are tagged by a
hash of their inputs, published once per hash by the `ci-images` job and PULLED by every
other CI job. macOS runs the pipeline's make targets in three Docker jobs instead of ten.

Hermetic: a fake `docker` on PATH logs every call; no registry, no build."""
from __future__ import annotations

import base64
import http.server
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
from conftest import makefiles_text  # noqa: E402  (the include-resolving Makefile reader)
WF = REPO / ".github" / "workflows"


def _copy_inputs(root: Path) -> Path:
    for rel in ("containers/test/Dockerfile", "containers/agent/Dockerfile",
                "tools/requirements.txt", "tools/requirements-dev.txt", "openspec/Dockerfile"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / rel, root / rel)
    # Agent-image tests compute the hash/context from the registry's own input list. Mirror it
    # here so a newly added hash input (e.g. .hermes/skills) is present in the fixture root too.
    import ci_images as _ci
    for rel in _ci.IMAGES["agent"][1]:
        src, dst = REPO / rel, root / rel
        if src.is_dir():
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    return root


def _fake_docker(tmp: Path, published: bool, cache_published: bool = True,
                 build_denied: str | None = None,
                 pull_rc: int | None = None,
                 inspect_out: str | None = None,
                 pull_flaky: int | None = None,
                 inspect_blip: int | None = None) -> tuple[dict, Path]:
    """`docker` that logs its args (and the build context's files) and answers the registry
    lookup / pull with `published`.

    `build_denied` makes the `buildx build --push` exit 1 and print exactly `build_denied` on
    stderr — the shape GHCR answers a fork-PR write with (issue #1673). With it unset the build
    succeeds.

    `pull_rc` overrides the PULL answer alone (issue #2518): a registry that HAS the tag
    (`published=True`) but fails the pull — the transient-failure shape the deferral must NOT fire
    for.

    `pull_flaky` (issue #5017) fails the FIRST N pulls and answers every pull after that: the
    transport blip the retry loop has to survive. `CI_IMAGE_PULL_BACKOFF=0` is set for every fake
    so a retry never sleeps in a test.

    `inspect_blip` (issue #5018) fails the FIRST N manifest lookups with the transport-shaped
    stderr `docker buildx imagetools inspect` really prints (`ERROR: failed to do request: Head
    ...: dial tcp ...: connect: connection refused`), then answers with `published`. An absent
    tag answers the way GHCR does, `ERROR: <ref>: not found` — an answer, not a transport failure.

    `GITHUB_EVENT_NAME` is scrubbed from the returned env: the unit gate runs pytest on
    `pull_request` runners, and tests must not inherit the ambient event (issue #2518). Tests that
    need an event set it explicitly.
    """
    log = tmp / "docker.log"
    rc = 0 if published else 1
    prc = rc if pull_rc is None else pull_rc
    flaky = 0 if pull_flaky is None else pull_flaky
    blip = 0 if inspect_blip is None else inspect_blip
    # The registry cache ref is probed separately: a NEW image's first publish has no cache
    # yet, and buildx fails to configure the importer then (so publish omits --cache-from).
    cache_rc = 0 if cache_published else 1
    denied = f'echo "{build_denied}" >&2; exit 1' if build_denied else "exit 0"
    # `inspect` answers with a fixed label value when asked (issue #2968 source-check tests);
    # by default it stays the old silent exit 0.
    inspect_case = (f'  inspect) echo "{inspect_out}" ;;\n'
                    if inspect_out is not None else "")
    script = f'''#!/bin/sh
echo "$*" >> "{log}"
case "$1 $2" in
  "buildx imagetools")
    case "$*" in *buildcache*) exit {cache_rc} ;; esac
    if [ {blip} -gt 0 ]; then
      n=$(grep -c "buildx imagetools inspect" "{log}" 2>/dev/null)
      if [ "${{n:-0}}" -le {blip} ]; then
        echo "ERROR: failed to do request: Head \\"https://ghcr.io/v2/asimov-agent/llgenie\\": dial tcp: connect: connection refused" >&2
        exit 1
      fi
    fi
    if [ {rc} -eq 0 ]; then exit 0; fi
    echo "ERROR: $4: not found" >&2
    exit 1 ;;
  "buildx build") for a in "$@"; do [ -d "$a" ] && ls "$a" | tr '\\n' ' ' | sed 's/^/CTX: /' >> "{log}" && echo >> "{log}"; done; {denied} ;;
esac
case "$1" in
{inspect_case}  pull)
    if [ {flaky} -eq 0 ]; then exit {prc}; fi
    n=$(grep -c "^pull " "{log}" 2>/dev/null)
    if [ "${{n:-0}}" -le {flaky} ]; then exit {prc}; fi
    exit 0 ;;
esac
exit 0
'''
    bindir = tmp / "bin"
    bindir.mkdir(exist_ok=True)
    (bindir / "docker").write_text(script)
    (bindir / "docker").chmod(0o755)
    env = {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}", "RUNTIME": "docker",
           "LLGENIE_REGISTRY": "ghcr.io/asimov-agent", "CI_IMAGE_PULL_BACKOFF": "0"}
    env.pop("GITHUB_EVENT_NAME", None)
    return env, log


def _ci_images(env: dict, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(REPO / "scripts" / "ci_images.py"), *args],
                          env=env, capture_output=True, text=True, timeout=60)


def _calls(log: Path) -> list[str]:
    return log.read_text().splitlines() if log.exists() else []


# ---------------------------------------------------------------------------
# the tag
# ---------------------------------------------------------------------------
def test_tag_follows_the_image_inputs(tmp_path):
    """The tag is a hash of exactly the image's inputs."""
    import ci_images

    # Given a repo copy with the test image's Dockerfile and both lockfiles
    root = _copy_inputs(tmp_path)
    test_tag, openspec_tag = ci_images.tag("test", root), ci_images.tag("openspec", root)

    # When a lockfile line is changed and the tags are computed again
    same = ci_images.tag("test", root)
    with (root / "tools/requirements-dev.txt").open("a") as f:
        f.write("pytest-timeout==2.3.1\n")
    changed = ci_images.tag("test", root)

    # Then the same inputs give the same tag
    assert same == test_tag and re.fullmatch(r"[0-9a-f]{12}", test_tag)

    # And the changed lockfile gives a different tag, while the openspec image's tag stays the same
    assert changed != test_tag
    assert ci_images.tag("openspec", root) == openspec_tag


def test_cache_ref_follows_the_image_content(tmp_path, monkeypatch):
    """The registry layer-cache ref names the exact content it caches (issue #2911)."""
    import ci_images

    # Given a repo copy with the test image's inputs
    monkeypatch.setenv("LLGENIE_REGISTRY", "ghcr.io/asimov-agent")
    root = _copy_inputs(tmp_path)

    # When the cache ref is computed for that content
    ref = ci_images.cache_ref("test", root)

    # Then it carries the content hash plus the -buildcache suffix, never a fixed name
    assert re.fullmatch(r"ghcr\.io/asimov-agent/llgenie/test:[0-9a-f]{12}-buildcache", ref), ref
    same = ci_images.cache_ref("test", root)

    # When a lockfile line is changed and the cache ref is computed again
    with (root / "tools/requirements-dev.txt").open("a") as f:
        f.write("pytest-timeout==2.3.1\n")
    changed = ci_images.cache_ref("test", root)

    # Then the ref moved with the content instead of replaying one fixed namespace
    assert changed != same and changed.endswith("-buildcache")


def test_ref_names_the_registry_and_the_hash(monkeypatch):
    """OCI refs are lowercase: a fork owner with capitals still gives a valid ref."""

    # Given LLGENIE_REGISTRY=ghcr.io/Asimov-Agent
    monkeypatch.setenv("LLGENIE_REGISTRY", "ghcr.io/Asimov-Agent/")
    import ci_images
    importlib.reload(ci_images)

    # When the refs of both images are printed
    refs = {n: ci_images.ref(n) for n in ("test", "openspec")}

    # Then they are ghcr.io/asimov-agent/llgenie/<name>:<12 hex>
    assert re.fullmatch(r"ghcr\.io/asimov-agent/llgenie/test:[0-9a-f]{12}", refs["test"]), refs
    assert re.fullmatch(r"ghcr\.io/asimov-agent/llgenie/openspec:[0-9a-f]{12}", refs["openspec"]), refs


# ---------------------------------------------------------------------------
# publish (CI job ci-images)
# ---------------------------------------------------------------------------
def test_publish_skips_a_published_hash(tmp_path):
    """An unchanged image costs one registry lookup, no build."""

    # Given a registry that already has the test image's hash tag
    env, log = _fake_docker(tmp_path, published=True)

    # When ci_images.py publish test runs
    r = _ci_images(env, "publish", "test")

    # Then it only looks the tag up and builds nothing
    assert r.returncode == 0, r.stdout + r.stderr
    calls = _calls(log)
    assert len(calls) == 1 and calls[0].startswith("buildx imagetools inspect ghcr.io/asimov-agent/llgenie/test:")
    assert "already published" in r.stdout


def test_publish_builds_both_arches_and_pushes_a_new_hash(tmp_path):
    """A new hash is built once, for both arches, with the registry layer cache, and pushed."""

    # Given a registry without the test image's hash tag
    env, log = _fake_docker(tmp_path, published=False)

    # When ci_images.py publish test runs
    r = _ci_images(env, "publish", "test")

    # Then one two-arch buildx build pushes it with --cache-from/--cache-to on the registry
    assert r.returncode == 0, r.stdout + r.stderr
    builds = [c for c in _calls(log) if c.startswith("buildx build")]
    assert len(builds) == 1, _calls(log)
    b = builds[0]
    assert "--platform linux/amd64,linux/arm64" in b and "--push" in b
    assert re.search(r"--cache-from type=registry,ref=ghcr\.io/asimov-agent/llgenie/test:[0-9a-f]{12}-buildcache", b), b
    assert re.search(r"--cache-to type=registry,ref=ghcr\.io/asimov-agent/llgenie/test:[0-9a-f]{12}-buildcache,mode=max", b), b
    assert "org.opencontainers.image.source=https://github.com/" in b

    # And its context holds the Dockerfile and both lockfiles
    ctx = next(c for c in _calls(log) if c.startswith("CTX: "))
    assert set(ctx[5:].split()) == {"Dockerfile", "requirements.txt", "requirements-dev.txt"}


def test_a_first_publish_omits_cache_from_but_keeps_cache_to(tmp_path):
    """A brand-new image reads no registry cache: buildx fails on a missing cache importer.

    This is the llgenie/agent case: the image did not exist yet, so
    `--cache-from ...:buildcache` made the build die with
    "failed to configure registry cache importer: ...:buildcache: not found", and the
    publish never happened. The write side (`--cache-to`) still seeds the cache.
    """

    # Given neither the image tag nor its cache ref on the registry (a first publish)
    env, log = _fake_docker(tmp_path, published=False, cache_published=False)

    # When publish runs
    r = _ci_images(env, "publish", "test")

    # Then it builds and pushes without --cache-from, and still writes the cache
    assert r.returncode == 0, r.stdout + r.stderr
    b = next(c for c in _calls(log) if c.startswith("buildx build"))
    assert "--cache-from" not in b, "a missing cache ref must not be probed as a source"
    assert re.search(r"--cache-to type=registry,ref=ghcr\.io/asimov-agent/llgenie/test:[0-9a-f]{12}-buildcache,mode=max", b), b
    assert "--push" in b


# ---------------------------------------------------------------------------
# fork-PR publish skip (issue #1673 — the #155 contract applied to CI images)
# ---------------------------------------------------------------------------
FORK_DENIED = "denied: installation not allowed to write organization package"


def test_a_fork_pr_skips_the_push_it_cannot_be_granted(tmp_path, monkeypatch):
    """A `pull_request` run whose `--push` is refused for the fork read-only reason skips loudly.

    A fork head's token is scoped to the BASE repository's packages read-only, so GHCR refuses the
    write outright — a permission GitHub will never grant, not a defect in the change. The image
    was built here; the run that lands the change on main publishes it (issue #1673/#155).
    """
    env, log = _fake_docker(tmp_path, published=False, build_denied=FORK_DENIED)
    env["GITHUB_EVENT_NAME"] = "pull_request"
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")

    r = _ci_images(env, "publish", "test")

    assert r.returncode == 0, r.stdout + r.stderr
    assert "::warning title=publish skipped::" in r.stdout, r.stdout
    assert "SKIP publish" in r.stdout and "issue #155" in r.stdout, r.stdout
    assert "FAIL" not in r.stdout
    assert any(c.startswith("buildx build") and "--push" in c for c in _calls(log))  # it did try


def test_a_push_run_denied_for_the_same_reason_still_fails(tmp_path, monkeypatch):
    """A push run's token CAN write, so a denial there is a real failure and must stay one."""
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")
    env, log = _fake_docker(tmp_path, published=False, build_denied=FORK_DENIED)
    env["GITHUB_EVENT_NAME"] = "push"

    r = _ci_images(env, "publish", "test")

    assert r.returncode == 1, r.stdout + r.stderr
    assert "FAIL" in r.stdout or r.stderr
    assert "SKIP publish" not in r.stdout and "::warning" not in r.stdout


def test_a_pull_request_denied_for_another_reason_still_fails(tmp_path, monkeypatch):
    """Only the write-permission denial is a skip: a network error or bad tag is a defect."""
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    env, log = _fake_docker(tmp_path, published=False,
                            build_denied="error: unauthorized: authentication required")
    env["GITHUB_EVENT_NAME"] = "pull_request"

    r = _ci_images(env, "publish", "test")

    assert r.returncode == 1, r.stdout + r.stderr
    assert "FAIL" in r.stdout or r.stderr
    assert "SKIP publish" not in r.stdout and "::warning" not in r.stdout


def test_publish_agent_pins_the_test_image_it_builds_from(tmp_path):
    """The agent (Hermes) image is built FROM the test image's published hash tag, so a
    rebuilt base must produce a new agent tag and the build passes --build-arg TEST_IMAGE=."""

    # Given a registry without the agent image's hash tag
    env, log = _fake_docker(tmp_path, published=False)

    # When ci_images.py publish agent runs
    r = _ci_images(env, "publish", "agent")

    # Then one amd64 buildx build pushes it, pinning the exact test image ref (the agent image
    # publishes amd64 only: it builds Hermes at build time, which times out under arm64 emulation)
    assert r.returncode == 0, r.stdout + r.stderr
    builds = [c for c in _calls(log) if c.startswith("buildx build")]
    assert len(builds) == 1, _calls(log)
    b = builds[0]
    assert "--platform linux/amd64" in b and "--push" in b
    assert "arm64" not in b
    assert re.search(r"-t ghcr\.io/asimov-agent/llgenie/agent:[0-9a-f]{12}", b), b
    assert "-t ghcr.io/asimov-agent/llgenie/agent:latest" in b, b
    assert re.search(r"--build-arg TEST_IMAGE=ghcr\.io/asimov-agent/llgenie/test:[0-9a-f]{12}", b), b

    # And its context holds the agent Dockerfile and EVERY script it COPYs. Read from the
    # registry's own input list rather than a literal set: a new COPY that is not a hash input
    # (or vice versa) is exactly the drift this assertion exists to catch.
    import ci_images as _ci
    root = _copy_inputs(tmp_path)
    ctx = next(c for c in _calls(log) if c.startswith("CTX: "))
    expected = {"Dockerfile"}
    for rel in _ci.IMAGES["agent"][1]:
        if rel == _ci.AGENT_SKILLS:
            continue  # hidden top-level dir is not listed by the fake docker's CTX logger
        expected.add(Path(rel).name)
    assert set(ctx[5:].split()) == expected, ctx


def test_agent_build_context_carries_checkout_skills(tmp_path):
    """Issue #3132: .hermes/skills must be a hashed input AND present under the COPY path."""
    import ci_images as _ci
    root = _copy_inputs(tmp_path)
    ctx = _ci.context("agent", root=root)
    try:
        assert (ctx / ".hermes" / "skills" / "issue-triage" / "SKILL.md").is_file()
        assert (ctx / ".hermes" / "skills" / "bot-unattended" / "SKILL.md").is_file()
        assert any(p.name == "SKILL.md" for p in (root / ".hermes" / "skills").rglob("SKILL.md"))
    finally:
        shutil.rmtree(ctx, ignore_errors=True)


def test_agent_image_registers_checkout_skills_after_provisioning():
    """Issue #3132: the per-profile loop must run after provisioning, when config.yaml exists."""
    root = Path(__file__).resolve().parent.parent
    dockerfile = (root / "containers" / "agent" / "Dockerfile").read_text()
    provision = dockerfile.index("python3 /opt/llgenie/bin/provision_agent_profiles.py")
    register = dockerfile.index("--dir /repo/.hermes/skills; \\")
    assert register > provision, "registration still runs before profiles exist"
    assert "COPY .hermes /repo/.hermes" in dockerfile
    invocation = [line for line in dockerfile.splitlines()
                  if "hermes -p llgenie-planner skills list" in line and "echo" not in line]
    assert len(invocation) == 1, invocation
    assert "--source local" not in invocation[0], invocation[0]
    assert "awk -F'│'" in dockerfile
    assert "grep -Fqx" in dockerfile


def test_dockerfile_skill_list_covers_every_checkout_skill_a_bot_leg_preloads():
    """Subset, not equality: a new bot skill must be added to the build check (issue #3132)."""
    root = Path(__file__).resolve().parent.parent
    available = {p.name for p in (root / ".hermes" / "skills").iterdir() if p.is_dir()}
    preloaded: set[str] = set()
    for wf in (root / ".github" / "workflows").glob("*.yml"):
        for match in re.finditer(r"-s\s+([A-Za-z0-9_,\-]+)", wf.read_text()):
            preloaded.update(tok for tok in match.group(1).split(",") if tok in available)
    dockerfile = (root / "containers" / "agent" / "Dockerfile").read_text()
    line = next(line for line in dockerfile.splitlines() if "for skill in " in line)
    match = re.search(r"for skill in ([^;]+); do", line)
    assert match is not None, line
    checked = set(match.group(1).split())
    assert preloaded <= checked, f"workflow skills missing from build check: {sorted(preloaded - checked)}"


def test_agent_dockerfile_has_no_latest_base_default():
    """(issue #2617) `FROM ${TEST_IMAGE}` may not default to the mutable `llgenie/test:latest`
    alias: every wired build path passes the hashed ref via `build_args`, so the Dockerfile
    carries NO default and a bare `docker build` fails loudly instead of baking a moving base."""

    dockerfile = (Path(__file__).resolve().parent.parent / "containers" / "agent" / "Dockerfile").read_text()
    arg_lines = [ln for ln in dockerfile.splitlines() if re.match(r"ARG TEST_IMAGE", ln)]
    assert arg_lines == ["ARG TEST_IMAGE"], arg_lines
    assert "llgenie/test:latest" not in dockerfile.split("FROM ${TEST_IMAGE}")[0].split("ARG TEST_IMAGE")[-1]


def test_agent_tag_changes_when_the_test_image_tag_changes(tmp_path):
    """The agent tag folds in the test image's tag, so a rebuilt base re-tags the agent."""

    import ci_images

    root = _copy_inputs(tmp_path)
    # the agent image's own inputs (its Dockerfile + every script it COPYs, plus the whole
    # agents/ tree) must exist in the copy — read from the registry's input list, so adding a
    # script cannot leave this behind (a directory input is copied as a tree)
    for rel in ("containers/agent/Dockerfile", *ci_images.IMAGES["agent"][1]):
        src, dst = REPO / rel, root / rel
        if src.is_dir():
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    before = ci_images.tag("agent", root)
    # a change to the test image's lockfile changes the test tag, hence the agent tag
    with (root / "tools/requirements-dev.txt").open("a") as f:
        f.write("pytest-timeout==2.3.1\n")
    after = ci_images.tag("agent", root)
    assert before != after and re.fullmatch(r"[0-9a-f]{12}", before)


def test_agent_tag_changes_when_a_lane_profile_changes(tmp_path):
    """A change inside agents/ (a lane SOUL.md or skill) must move the agent image tag — that is
    what makes a stale image visible: a job pulling :latest pulls an image that carries the lanes
    of THIS commit, not whatever the agent image last happened to be built with (issue #2181)."""

    import ci_images

    root = _copy_inputs(tmp_path)
    for rel in ("containers/agent/Dockerfile", *ci_images.IMAGES["agent"][1]):
        src, dst = REPO / rel, root / rel
        if src.is_dir():
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    before = ci_images.tag("agent", root)
    # the lane tree is a hash input: edit a manifest lane's rulebook and the tag must move
    soul = root / "agents" / "llgenie-planner" / "SOUL.md"
    soul.write_text(soul.read_text() + "\n# a rule the lane gained\n")
    after = ci_images.tag("agent", root)
    assert before != after and re.fullmatch(r"[0-9a-f]{12}", before)


def test_agent_context_carries_the_agents_tree_under_its_own_subdir():
    """The agent Dockerfile COPYs agents/ — a flat context would collide every lane's SOUL.md
    onto the same basename, so the whole tree lands under agents/ preserving subpaths (issue
    #2181)."""

    import ci_images

    ctx = ci_images.context("agent")
    try:
        a = ctx / "agents"
        assert a.is_dir(), "the agents/ tree must be in the context"
        assert (a / "manifest.json").is_file()
        assert (a / "llgenie-planner" / "SOUL.md").is_file()
        # and the install scripts still sit flat at the context root, as the Dockerfile COPYs them
        assert (ctx / "install_hermes_ci.sh").is_file()
        assert (ctx / "Dockerfile").is_file()
    finally:
        shutil.rmtree(ctx)


def test_publish_agent_moves_latest_when_the_hash_is_already_published(tmp_path):
    """An already-published agent hash is not rebuilt, and :latest still moves onto it.

    The hash `74d0fa987227` was pushed with no :latest tag. A publish that returned
    after the inspect would leave every pull of :latest with nothing to fetch.
    """

    # Given a registry that already has the agent image's hash tag
    env, log = _fake_docker(tmp_path, published=True)

    # When ci_images.py publish agent runs
    r = _ci_images(env, "publish", "agent")

    # Then it does not build, and imagetools points :latest at the hash
    assert r.returncode == 0, r.stdout + r.stderr
    calls = _calls(log)
    assert not [c for c in calls if c.startswith("buildx build")], calls
    create = [c for c in calls if c.startswith("buildx imagetools create")]
    assert len(create) == 1, calls
    assert "ghcr.io/asimov-agent/llgenie/agent:latest" in create[0], create[0]
    assert re.search(r"ghcr\.io/asimov-agent/llgenie/agent:[0-9a-f]{12}", create[0]), create[0]
    assert "now points at it" in r.stdout


def test_publish_agent_force_rebuilds_a_hash_already_published(tmp_path):
    """The dispatch `force` input rebuilds + pushes even a hash already on GHCR (issue #990).

    Without `--force` the publish above only points :latest at a published hash. The
    workflow's `force` input is passed through as `make publish-agent-image FORCE=--force`,
    and the script must then do a real amd64 build+push of the hash instead of skipping it.
    """

    # Given a registry that already has the agent image's hash tag
    env, log = _fake_docker(tmp_path, published=True)

    # When publish agent --force runs
    r = _ci_images(env, "publish", "agent", "--force")

    # Then it DOES rebuild and push (force overrides the already-published skip), amd64 only
    assert r.returncode == 0, r.stdout + r.stderr
    builds = [c for c in _calls(log) if c.startswith("buildx build")]
    assert len(builds) == 1, _calls(log)
    assert "--platform linux/amd64" in builds[0] and "--push" in builds[0], builds[0]
    assert re.search(r"-t ghcr\.io/asimov-agent/llgenie/agent:[0-9a-f]{12}", builds[0]), builds[0]
    assert "-t ghcr.io/asimov-agent/llgenie/agent:latest" in builds[0], builds[0]


def test_agent_pull_uses_latest(tmp_path):
    """Agent pulls fetch GHCR :latest. The content hash is not the pull ref."""

    # Given a registry that answers the pull
    env, log = _fake_docker(tmp_path, published=True)

    # When ci_images.py pull agent runs
    r = _ci_images(env, "pull", "agent")

    # Then the only pull is :latest, retagged to the local name
    assert r.returncode == 0, r.stdout + r.stderr
    latest = "ghcr.io/asimov-agent/llgenie/agent:latest"
    assert _calls(log) == [f"pull {latest}", f"tag {latest} llgenie/agent:latest"]


def test_agent_ensure_pulls_latest(tmp_path):
    """make agent-image pulls GHCR :latest and does not build when that tag exists."""

    # Given a registry that answers the pull
    env, log = _fake_docker(tmp_path, published=True)

    # When ci_images.py ensure agent runs
    r = _ci_images(env, "ensure", "agent")

    # Then it pulls :latest and does not build
    assert r.returncode == 0, r.stdout + r.stderr
    assert _calls(log)[0] == "pull ghcr.io/asimov-agent/llgenie/agent:latest"
    assert "pulled, not built" in r.stdout
    assert not [c for c in _calls(log) if c.startswith("build ")]


# ---------------------------------------------------------------------------
# pull (every CI job) and ensure (a dev host)
# ---------------------------------------------------------------------------
def test_ci_pull_fails_loudly_and_never_builds(tmp_path):
    """A CI job never builds a CI image: a missing tag fails the job."""

    # Given a registry without the test image's hash tag
    env, log = _fake_docker(tmp_path, published=False)

    # When ci_images.py pull test runs
    r = _ci_images(env, "pull", "test")

    # Then it exits non-zero, names the missing ref and never builds (a manifest lookup is not
    # a build, issue #5017)
    assert r.returncode == 1
    assert "ghcr.io/asimov-agent/llgenie/test:" in r.stderr and "never build" in r.stderr
    assert not [c for c in _calls(log) if c.startswith(("build ", "buildx build"))], _calls(log)


def test_ci_pull_tags_the_local_name(tmp_path):
    """The pulled image gets the local name every make target runs (TEST_IMG)."""

    # Given a registry with the test image's hash tag
    env, log = _fake_docker(tmp_path, published=True)

    # When ci_images.py pull test runs
    r = _ci_images(env, "pull", "test")

    # Then the hash ref is pulled and tagged llgenie/test:latest
    assert r.returncode == 0, r.stdout + r.stderr
    calls = _calls(log)
    ref = calls[0].split()[1]
    assert calls == [f"pull {ref}", f"tag {ref} llgenie/test:latest"]
    assert re.fullmatch(r"ghcr\.io/asimov-agent/llgenie/test:[0-9a-f]{12}", ref), ref
    assert "TEST_IMG := llgenie/test:latest" in makefiles_text(REPO)


def test_pull_defers_to_a_local_build_for_a_pull_request_run(tmp_path):
    """A pull_request run can never publish a CI-image hash its own change moved (fork head,
    issue #155), so its consumers must not red on a pull the run itself cannot satisfy: the pull
    DEFERS the publish to the landing run and builds the same Dockerfile locally (issue #2518,
    measured shape: PR #2517, four legs red at `pull test`)."""

    # Given a registry without the test image's hash tag, in a pull_request run
    env, log = _fake_docker(tmp_path, published=False)
    env["GITHUB_EVENT_NAME"] = "pull_request"

    # When ci_images.py pull test runs
    r = _ci_images(env, "pull", "test")

    # Then the job is not red: the deferral names the landing publish and issue #2518
    assert r.returncode == 0, r.stdout + r.stderr
    assert "::warning title=publish deferred::" in r.stdout
    assert "DEFER publish" in r.stdout and "issue #2518" in r.stdout

    # And the image is built locally from a temp context that is then removed
    builds = [c for c in _calls(log) if c.startswith("build -t llgenie/test:latest ")]
    assert len(builds) == 1, _calls(log)
    assert not Path(builds[0].split()[-1]).exists()

    # And nothing is pushed or published by this run
    assert not [c for c in _calls(log) if c.startswith("buildx build")], _calls(log)


def test_pull_request_run_pulls_a_published_tag_without_building(tmp_path):
    """A same-repo pull_request already published its moved tag mid-run (measured: PR #1738):
    that pull stays a pull, with no deferral and no build."""

    # Given a registry with the test image's hash tag, in a pull_request run
    env, log = _fake_docker(tmp_path, published=True)
    env["GITHUB_EVENT_NAME"] = "pull_request"

    # When ci_images.py pull test runs
    r = _ci_images(env, "pull", "test")

    # Then the hash ref is pulled and tagged, nothing is built, and no deferral is printed
    assert r.returncode == 0, r.stdout + r.stderr
    calls = _calls(log)
    assert all(not c.startswith(("build ", "buildx build")) for c in calls), calls
    assert calls[1].endswith(" llgenie/test:latest"), calls
    assert "DEFER" not in r.stdout


def test_push_run_pull_still_never_builds_a_missing_tag(tmp_path):
    """A push run's publish already ran before its consumers: a missing tag stays a loud failure,
    and the never-build contract is unchanged outside a pull_request run (issue #2518)."""

    # Given a registry without the test image's hash tag, in a push run
    env, log = _fake_docker(tmp_path, published=False)
    env["GITHUB_EVENT_NAME"] = "push"

    # When ci_images.py pull test runs
    r = _ci_images(env, "pull", "test")

    # Then it exits non-zero with the never-build error and builds nothing
    assert r.returncode == 1
    assert "ghcr.io/asimov-agent/llgenie/test:" in r.stderr and "never build" in r.stderr
    assert not [c for c in _calls(log) if c.startswith(("build ", "buildx build"))], _calls(log)


def test_pull_request_run_with_a_published_tag_and_a_failed_pull_still_reds(tmp_path):
    """The deferral is only for genuinely unpublished tags: a pull_request run whose tag IS on
    the registry but whose pull fails (network/daemon) fails like any other failed pull
    (issue #2518), and names the transport failure rather than a publish gap (issue #5017)."""

    # Given a registry WITH the tag but a failing pull, in a pull_request run
    env, log = _fake_docker(tmp_path, published=True, pull_rc=1)
    env["GITHUB_EVENT_NAME"] = "pull_request"

    # When ci_images.py pull test runs
    r = _ci_images(env, "pull", "test")

    # Then the run is red on the unreachable verdict, never claims the tag is missing, and
    # builds nothing
    assert r.returncode == 1, r.stdout + r.stderr
    assert "UNREACHABLE" in r.stderr and "not a publish gap" in r.stderr
    assert "is not published" not in r.stderr
    assert "DEFER" not in r.stdout
    assert not [c for c in _calls(log) if c.startswith(("build ", "buildx build"))], _calls(log)


def test_a_pull_that_fails_then_answers_retries_and_succeeds(tmp_path):
    """A registry blip costs a retry, not a red job: the measured shape of main run
    46942481390, where the same tag pulled fine in two sibling jobs minutes apart
    (issue #5017)."""

    # Given a registry that fails the first two pulls and answers the third
    env, log = _fake_docker(tmp_path, published=True, pull_rc=1, pull_flaky=2)

    # When ci_images.py pull test runs
    r = _ci_images(env, "pull", "test")

    # Then the pull succeeds on attempt 3 and the image is tagged, with no build
    assert r.returncode == 0, r.stdout + r.stderr
    assert "pulled on attempt 3/3" in r.stdout, r.stdout + r.stderr
    calls = _calls(log)
    assert len([c for c in calls if c.startswith("pull ")]) == 3, calls
    assert calls[-1].startswith("tag ")


def test_a_blip_deeper_than_the_attempts_exhausts_and_names_transport(tmp_path):
    """When every attempt fails, the verdict is UNREACHABLE — never a publish gap — and the
    job still fails, because it has no image to run (issue #5017)."""

    # Given a registry with the manifest but every pull failing, in a push run
    env, log = _fake_docker(tmp_path, published=True, pull_rc=1)
    env["GITHUB_EVENT_NAME"] = "push"

    # When ci_images.py pull test runs
    r = _ci_images(env, "pull", "test")

    # Then it exits 1 naming the transport failure, retries the default 3 times, and builds nothing
    assert r.returncode == 1, r.stdout + r.stderr
    assert "UNREACHABLE ghcr.io/asimov-agent/llgenie/test:" in r.stderr
    assert "all 3 pull(s) failed" in r.stderr
    assert "is not published" not in r.stderr
    assert len([c for c in _calls(log) if c.startswith("pull ")]) == 3, _calls(log)
    assert not [c for c in _calls(log) if c.startswith(("build ", "buildx build"))], _calls(log)


def test_an_absent_tag_still_reports_a_publish_gap_after_the_retries(tmp_path):
    """The retry does not hide a genuinely missing tag: a push run whose manifest is absent
    keeps the never-build contract (issue #2518), after exhausting the attempts (#5017)."""

    # Given a registry without the tag, in a push run
    env, log = _fake_docker(tmp_path, published=False)
    env["GITHUB_EVENT_NAME"] = "push"

    # When ci_images.py pull test runs
    r = _ci_images(env, "pull", "test")

    # Then it exits 1 with the never-build error and never calls the registry unreachable
    assert r.returncode == 1, r.stdout + r.stderr
    assert "is not published" in r.stderr and "never build" in r.stderr
    assert "UNREACHABLE" not in r.stderr
    assert not [c for c in _calls(log) if c.startswith(("build ", "buildx build"))], _calls(log)


def test_a_pull_request_run_defers_only_after_the_retries_fail(tmp_path):
    """The issue #2518 deferral survives the retry: a pull_request run whose tag is genuinely
    absent still builds locally instead of reddening."""

    # Given a registry without the tag, in a pull_request run
    env, log = _fake_docker(tmp_path, published=False)
    env["GITHUB_EVENT_NAME"] = "pull_request"

    # When ci_images.py pull test runs
    r = _ci_images(env, "pull", "test")

    # Then the deferral fires and the local build happens
    assert r.returncode == 0, r.stdout + r.stderr
    assert "DEFER publish" in r.stdout
    assert [c for c in _calls(log) if c.startswith("build ")], _calls(log)


def test_a_missing_or_malformed_attempt_knob_warns_and_uses_the_default(tmp_path):
    """The retry knobs are env-tunable, and a malformed value warns instead of crashing the
    job (issue #5017)."""

    # Given a registry that fails every pull and a nonsense attempt count
    env, log = _fake_docker(tmp_path, published=True, pull_rc=1)
    env["CI_IMAGE_PULL_ATTEMPTS"] = "not-a-number"

    # When ci_images.py pull test runs
    r = _ci_images(env, "pull", "test")

    # Then the warning names the value, the default 3 attempts are used, and the verdict is red
    assert r.returncode == 1, r.stdout + r.stderr
    assert "CI_IMAGE_PULL_ATTEMPTS='not-a-number' is not an integer" in r.stdout, r.stdout
    assert len([c for c in _calls(log) if c.startswith("pull ")]) == 3, _calls(log)


def test_the_attempt_knob_bounds_the_retries(tmp_path):
    """CI_IMAGE_PULL_ATTEMPTS=1 pulls once — the knob a caller uses to keep a job short."""

    # Given a registry that fails every pull and a single attempt
    env, log = _fake_docker(tmp_path, published=True, pull_rc=1)
    env["CI_IMAGE_PULL_ATTEMPTS"] = "1"

    # When ci_images.py pull test runs
    r = _ci_images(env, "pull", "test")

    # Then exactly one pull happened and the verdict is still the transport one
    assert r.returncode == 1, r.stdout + r.stderr
    assert len([c for c in _calls(log) if c.startswith("pull ")]) == 1, _calls(log)
    assert "UNREACHABLE" in r.stderr


def test_ensure_pulls_after_a_blip_instead_of_building(tmp_path):
    """A dev host does not rebuild an image because of one failed pull: the retry answers
    and the local build never happens (issue #5017)."""

    # Given a registry that fails the first pull and answers the second
    env, log = _fake_docker(tmp_path, published=True, pull_rc=1, pull_flaky=1)

    # When ci_images.py ensure test runs
    r = _ci_images(env, "ensure", "test")

    # Then the image is pulled, tagged, and nothing is built
    assert r.returncode == 0, r.stdout + r.stderr
    assert "pulled, not built" in r.stdout
    assert not [c for c in _calls(log) if c.startswith("build ")], _calls(log)


def test_ensure_names_a_blip_before_falling_back_to_a_build(tmp_path):
    """When the host cannot reach a published tag at all, `ensure` says the registry is
    unreachable — not that the tag is missing — before building locally (issue #5017)."""

    # Given a registry with the manifest but a pull that never succeeds
    env, log = _fake_docker(tmp_path, published=True, pull_rc=1)

    # When ci_images.py ensure test runs
    r = _ci_images(env, "ensure", "test")

    # Then it builds locally with the unreachable reason, never the not-published reason
    assert r.returncode == 0, r.stdout + r.stderr
    assert "UNREACHABLE" in r.stdout and "is not published" not in r.stdout
    assert [c for c in _calls(log) if c.startswith("build ")], _calls(log)


def test_a_lookup_that_answers_not_found_is_absence_not_unreachable(tmp_path):
    """The registry's `not found` is an answer about the tag, not a transport failure: the
    lookup decides on the first try and the pull still reports the publish gap (issue #5018)."""

    # Given a registry that answers every lookup with `ERROR: <ref>: not found`
    env, log = _fake_docker(tmp_path, published=False)

    # When ci_images.py pull test runs
    r = _ci_images(env, "pull", "test")

    # Then the pull fails with the publish gap, and the lookup answered once — no retry
    assert r.returncode == 1, r.stdout + r.stderr
    assert "is not published" in r.stderr
    assert "UNREACHABLE" not in r.stderr + r.stdout
    lookups = [c for c in _calls(log) if "buildx imagetools inspect" in c]
    assert len(lookups) == 1, lookups


def test_a_flaky_lookup_is_retried_before_it_answers(tmp_path):
    """A lookup that dies on transport twice and answers on the third try decides the tag is
    published — the retry absorbs the blip instead of calling it a publish gap (issue #5018)."""

    # Given a registry whose first two manifest lookups fail on transport
    env, log = _fake_docker(tmp_path, published=True, pull_rc=1, inspect_blip=2)

    # When ci_images.py pull test runs
    r = _ci_images(env, "pull", "test")

    # Then the pull fails, the lookup retries three times, and the verdict names the registry
    # unreachable rather than the tag missing
    assert r.returncode == 1, r.stdout + r.stderr
    assert "UNREACHABLE" in r.stderr and "is not published" not in r.stderr
    lookups = [c for c in _calls(log) if "buildx imagetools inspect" in c]
    assert len(lookups) == 3, lookups
    assert "attempt 1/3" in r.stdout and "attempt 2/3" in r.stdout, r.stdout


def test_an_exhausted_pull_with_an_inconclusive_lookup_reports_unreachable(tmp_path):
    """When neither the pull nor the lookup ever reaches the registry, the job says the registry
    is unreachable — it never claims the tag is missing (issue #5018)."""

    # Given a registry that answers nothing at all
    env, log = _fake_docker(tmp_path, published=False, pull_rc=1, inspect_blip=9)

    # When ci_images.py pull test runs
    r = _ci_images(env, "pull", "test")

    # Then the failure names the unreachable registry and never a publish gap, and no build runs
    assert r.returncode == 1, r.stdout + r.stderr
    assert "UNREACHABLE" in r.stderr and "inconclusive" in r.stderr
    assert "is not published" not in r.stderr
    assert not [c for c in _calls(log) if c.startswith(("build ", "buildx build"))], _calls(log)


def test_a_pull_request_run_with_an_unreachable_registry_still_never_builds(tmp_path):
    """The #2518 deferral is for a tag a PR actually moved. With an inconclusive lookup the PR
    run has no evidence of one, so it fails loudly instead of building (issue #5018)."""

    # Given a pull_request run against a registry that answers nothing
    env, log = _fake_docker(tmp_path, published=False, pull_rc=1, inspect_blip=9)
    env["GITHUB_EVENT_NAME"] = "pull_request"

    # When ci_images.py pull test runs
    r = _ci_images(env, "pull", "test")

    # Then the job is red with the unreachable reason and the DEFER build never happens
    assert r.returncode == 1, r.stdout + r.stderr
    assert "UNREACHABLE" in r.stderr and "DEFER" not in r.stdout + r.stderr
    assert not [c for c in _calls(log) if c.startswith(("build ", "buildx build"))], _calls(log)


def test_manifest_lookup_returns_the_three_answers(monkeypatch):
    """`manifest_lookup` reports published, absent, or inconclusive — never a guess (issue #5018)."""

    import ci_images

    answers = iter([ci_images.UNREACHABLE + ": dial tcp: connection refused",
                    ci_images.MANIFEST_UNKNOWN + ": not found"])
    calls = []

    def fake_lookup(ref):
        calls.append(ref)
        reason = next(answers)
        return (False, reason) if reason else (True, "")

    monkeypatch.setattr(ci_images, "_lookup_once", fake_lookup)
    monkeypatch.setenv("CI_IMAGE_PULL_ATTEMPTS", "2")
    monkeypatch.setenv("CI_IMAGE_PULL_BACKOFF", "0")

    answer, attempts, reason = ci_images.manifest_lookup("ghcr.io/x/test:abc")
    assert answer is False and attempts == 2
    assert reason.startswith(ci_images.MANIFEST_UNKNOWN)


def test_manifest_lookup_reports_inconclusive_when_every_attempt_dies(monkeypatch):
    """Every attempt failing on transport is inconclusive, not absence (issue #5018)."""

    import ci_images

    monkeypatch.setattr(ci_images, "_lookup_once",
                        lambda ref: (False, ci_images.UNREACHABLE + ": dial tcp: timeout"))
    monkeypatch.setenv("CI_IMAGE_PULL_ATTEMPTS", "3")
    monkeypatch.setenv("CI_IMAGE_PULL_BACKOFF", "0")

    answer, attempts, reason = ci_images.manifest_lookup("ghcr.io/x/test:abc")
    assert answer is None and attempts == 3
    assert reason.startswith(ci_images.UNREACHABLE)
    assert ci_images.published("ghcr.io/x/test:abc") is False


def test_local_image_is_pulled_when_published(tmp_path):
    """make test-image on a dev host pulls the published image of the current inputs."""

    # Given a registry with the test image's hash tag
    env, log = _fake_docker(tmp_path, published=True)

    # When ci_images.py ensure test runs
    r = _ci_images(env, "ensure", "test")

    # Then it pulls and tags llgenie/test:latest without a build
    assert r.returncode == 0, r.stdout + r.stderr
    calls = _calls(log)
    assert [c.split()[0] for c in calls] == ["pull", "tag"] and calls[1].endswith(" llgenie/test:latest")
    assert "pulled, not built" in r.stdout


def test_local_image_is_built_when_not_published_yet(tmp_path):
    """An edited Dockerfile/lockfile has no published hash yet: the dev host builds it."""

    # Given a registry without the test image's hash tag (an edited lockfile)
    env, log = _fake_docker(tmp_path, published=False)

    # When ci_images.py ensure test runs
    r = _ci_images(env, "ensure", "test")

    # Then it builds llgenie/test:latest from the Dockerfile and both lockfiles and says why
    assert r.returncode == 0, r.stdout + r.stderr
    builds = [c for c in _calls(log) if c.startswith("build ")]
    assert len(builds) == 1 and builds[0].startswith("build -t llgenie/test:latest "), _calls(log)
    ctx = Path(builds[0].split()[-1])
    assert not ctx.exists()  # the temp context is removed after the build
    assert "is not published" in r.stdout


# ---------------------------------------------------------------------------
# workflows
# ---------------------------------------------------------------------------
def _jobs(name: str) -> dict:
    return yaml.safe_load((WF / name).read_text())["jobs"]


def _runs(job: dict) -> list[str]:
    return [st.get("run", "") or "" for st in job.get("steps", [])]


def test_no_ci_job_builds_a_ci_image():
    """Only ci-images builds a CI image; every other job pulls it and needs ci-images."""

    # Given every workflow in .github/workflows
    ci = _jobs("ci.yml")
    pipeline = _jobs("pipeline.yml")
    published = {}
    every = {**{f"ci/{k}": v for k, v in ci.items()}, **{f"pipeline/{k}": v for k, v in pipeline.items()},
             **{f"published/{k}": v for k, v in published.items()}}

    # When their run: steps are read
    runs = {name: "\n".join(_runs(job)) for name, job in every.items()}

    # Then none runs make test-image or make openspec-image, only ci-images runs make publish-ci-images.
    # One deliberate exception: pipeline.yml's `linux / openspec` calls `make openspec-image`
    # (pull-or-build, mirroring scope.yml), because a fork PR's read-only token can never publish a
    # NEW openspec hash and a hard pull would red the gate for a write GitHub will never grant
    # (issue #1673; tracked by test_ci_images.py#test_openspec_gate_uses_pull_or_build_mirroring_scope).
    allows_openspec_build = {"pipeline/openspec"}
    for name, text in runs.items():
        if name in allows_openspec_build:
            assert "make openspec-image" in text and "make openspec-image-pull" not in text, name
            continue
        assert not re.search(r"make (test-image|openspec-image)(\s|$)", text), name
        assert ("make publish-ci-images" in text) == (name == "ci/ci-images"), name

    # And no CI job may call the strict `openspec-image-pull` anywhere: on a fork PR its hash is
    # never published and a hard pull reds for a write GitHub will never grant (issue #1655/#1673).
    # Every CI consumer that reaches the openspec image must go through `make openspec-image`
    # (pull-or-build). A new job reverting to strict pull fails here and the #1655 class repeats.
    assert not any("make openspec-image-pull" in t for t in runs.values()), \
        "no CI job may use the strict openspec-image-pull target (fork PRs can never publish it)"

    # And every job that reaches a CI image needs ci-images, directly or through its caller.
    # `make openspec-image` (pull-or-build) reaches the image too, so its job must keep the
    # ci-images dependency even though it may fall back to building a fork's own Dockerfile
    # when the pull is impossible (issue #1673).
    pulls = {n for n, t in runs.items()
             if "make test-image-pull" in t or "make test-env" in t
             or "make openspec-image-pull" in t or "make openspec-image\n" in t or " make openspec-image" in t}
    assert pulls, "no job pulls the CI images"
    callers = {"pipeline": ("linux",),
               }
    for name in pulls:
        wf, job = name.split("/", 1)
        if wf == "ci":
            assert "ci-images" in ci[job]["needs"], name
        else:
            for caller in callers[wf]:
                needs = ci[caller]["needs"]
                # published.yml runs after engine-published-test, which needs ci-images
                chain = needs if "ci-images" in needs else ci[needs[0]]["needs"]
                assert "ci-images" in chain, (name, caller)

    # And ci-images publishes with a write token and the multi-arch builder
    img = ci["ci-images"]
    assert img["permissions"]["packages"] == "write"
    uses = [st.get("uses", "").split("@")[0] for st in img["steps"]]
    assert "docker/setup-qemu-action" in uses and "docker/setup-buildx-action" in uses


def test_openspec_gate_uses_pull_or_build_mirroring_scope():
    """pipeline.yml's `linux / openspec` must call `make openspec-image` (pull-or-build), not the
    strict `openspec-image-pull` — so a fork PR, whose read-only token can never publish a NEW
    openspec hash, builds the change's own Dockerfile instead of redding for a write GitHub will
    never grant (issue #1655/#1673). Mirrors scope.yml's openspec gate. A regression back to a hard
    `pull` fails this test and the #1655 fork-PR red repeats."""
    pipeline = _jobs("pipeline.yml")
    scope = _jobs("scope.yml")
    openspec = pipeline["openspec"]
    # The Linux-only step before ci-openspec is the image-gate seam: it must pull-or-build.
    assert any("make openspec-image" in st.get("run", "")
               for st in openspec["steps"]), "openspec job must pull-or-build (make openspec-image)"
    assert not any("make openspec-image-pull" in st.get("run", "")
                   for st in openspec["steps"]), "openspec job must NOT use strict openspec-image-pull"
    # scope.yml holds the same seam (regression guard against divergence).
    assert any("make openspec-image" in st.get("run", "")
               for _j in scope.values() for st in _j.get("steps", []) if "openspec" in st.get("name", ""))


def _make_targets(job: dict) -> list[str]:
    return [m for r in _runs(job) for m in re.findall(r"make (ci-[a-z0-9-]+)", r)]


def test_only_linux_calls_the_pipeline_file_and_no_macos_runner_is_requested():
    """CI is Linux-only (#870): the macOS group is GONE, not conditionally skipped.

    `pipeline.yml` keeps its `runner` input, so macOS coverage can be restored by adding a caller
    back - but while no caller passes a macOS label, no check on this repository exercises macOS.
    """

    # Given ci.yml and the shared pipeline
    ci, linux = _jobs("ci.yml"), _jobs("pipeline.yml")

    # When the callers of the pipeline are read
    callers = {n: j for n, j in ci.items() if j.get("uses") == "./.github/workflows/pipeline.yml"}

    # Then  exactly one caller remains, on ubuntu-latest, carrying the row selection (#859: the
    #       guard's decision, so the top-tier row follows the `ci:slow` label while every other row
    #       of the same call is unchanged) ...
    assert set(callers) == {"linux"}, callers
    lw = callers["linux"]["with"]
    assert lw["runner"] == "ubuntu-latest"
    # the row-selection input is the guard's output, with a fallback so a guard that BODY-reds and
    # never reaches its `rows` step (a failed job's outputs are not propagated) still lets the call
    # start with the PR-safe placeholder (issue #2285); the linux caller itself carries an `if` that
    # overrides the needs-skip on a guard body-text red so the code fan-out is measured, not skipped
    assert "needs.guard.outputs.top_tier_rows" in lw["top_tier_rows"] and " || " in lw["top_tier_rows"]
    assert "always()" in callers["linux"]["if"] and "needs['ci-images'].result" in callers["linux"]["if"]
    # ... no macOS job survived in any form, and no macOS label is named anywhere in the workflow
    assert not [n for n in ci if "macos" in n.lower()], list(ci)
    assert "macos-15-intel" not in (REPO / ".github/workflows/ci.yml").read_text()
    # ... and the shared file was not forked into a Linux-only copy
    assert not (REPO / ".github" / "workflows" / "pipeline-macos.yml").exists()

    # And each job runs one target, once (no combined job, nothing runs twice)
    targets = sorted(t for j in linux.values() for t in _make_targets(j) if t != "ci-free-disk")
    assert len(linux) == 7 and len(set(targets)) == len(targets) == 7

    # And no job has an if: (nothing shows as skipped on either OS)
    assert not [n for n, j in linux.items() if "if" in j]


def test_every_pipeline_job_runs_one_ci_make_target():
    """Each Linux pipeline job is ONE make ci-<job> target, so both OSes run the same commands."""

    # Given pipeline.yml and the Makefile
    jobs = _jobs("pipeline.yml")
    mk = makefiles_text(REPO)

    # When each job's steps are read
    targets = {n: [t for t in _make_targets(j) if t != "ci-free-disk"] for n, j in jobs.items()}

    # Then it runs exactly one make ci-<job>, which exists in the Makefile
    for name, ts in targets.items():
        assert ts == [f"ci-{name}"], (name, ts)
        assert re.search(rf"^ci-{name}:", mk, re.M), name

    # And ci-install only prepares the environment, then runs make install, the
    # installed llgenie dry run, and make uninstall as separate make targets.
    # macOS never runs those inside a container.
    recipe = mk.split("\nci-install:", 1)[1].split("\n\n", 1)[0]
    assert "$(MAKE) test-env" in recipe
    # product-only (issue #1027): ci-install installs the llgenie tool, never engine images
    assert "$(MAKE) ci-install-product" in recipe and "$(MAKE) ci-install-dry" in recipe
    assert "ci-wait-engine-images" not in recipe and "ci-install-run" not in recipe
    assert "$(MAKE) ci-install-uninstall" in recipe and "test-install-ci" not in recipe
    # ci-install-product is OS-neutral: pure venv + launcher + smoke, no engine pull, no branch
    prod = mk.split("\nci-install-product:", 1)[1].split("\n\n", 1)[0]
    assert "$(MAKE) venv-install" in prod and "$(MAKE) link" in prod and "$(MAKE) smoke" in prod
    # product-only: it must NOT pull or version-test any inference engine
    assert "engine-launchers" not in prod and "test-built-engine" not in prod and "ci-wait-engine-images" not in prod
    dry = mk.split("\nci-install-dry:", 1)[1].split("\n\n", 1)[0]
    assert '"$(BIN)/llgenie" --dry' in dry
    assert "$$HOME/bin/llgenie --dry" in dry.split("else", 1)[1]
    undo = mk.split("\nci-install-uninstall:", 1)[1].split("\n\n", 1)[0]
    assert "$(MAKE) uninstall" in undo and "Darwin" in undo
    # The in-container Linux branch must create ~/bin before placing the foreign-file witness,
    # because the producer install-leg (@ test-engine-install) never ran `make install` here
    # (which is what creates ~/bin on the witness path): otherwise `touch ~/bin/not-ours`
    # fails with "No such file or directory" and the leg reds (run 41236321425).
    assert "mkdir -p ~/bin && touch ~/bin/not-ours" in undo.split("else", 1)[1]

    # And the install job also exercises the INSTALLED launcher's argument surface in dry
    # run (issue #236): bare --dry is not the whole CLI, and every grid dry run in the unit
    # stage goes through scripts/llgenie_serve.py, never the wrapper a user runs.
    assert "$(MAKE) ci-install-dry-args" in recipe
    args = mk.split("\nci-install-dry-args:", 1)[1].split("\n\n", 1)[0]
    assert "tests/test_cli_dry_run_matrix.py" in args
    assert "$(ENGINE_TEST_RUN)" in args.split("else", 1)[1]      # Linux: the same HOME make install wrote
    assert "$(TEST_RUN)" in args.split("else", 1)[0]             # macOS: the 3.11 venv, no container
    assert "ci-install-dry-args" in mk.split("\n.PHONY:", 1)[1].split("\n\n", 1)[0]


# Job-level if: forms that do not skip a job in a normal push run with engines
# to build. A PR that changes no engine params still emits one `none` row:
# GitHub fails a workflow whose matrix include list is empty BEFORE the job if:
# is evaluated (run 38105450418). The none row is skipped; it builds nothing.
_PUSH_WAIT = (
    "${{!cancelled()&&github.event_name=='push'}}",
    "${{!cancelled()&&github.event_name=='push'&&needs.engine-matrix.result=='success'}}",
    "${{!cancelled()&&github.event_name=='push'&&needs.engine-published-test.result=='success'}}",
    # linux-published must run on a PR too: a skipped uses: job never reports
    # the required install-published-* check names (PR #126).
    "${{!cancelled()&&(github.event_name=='pull_request'||needs.engine-image.result=='success')}}",
)


def _job_if_allowed(cond):
    """A job if: may only wait for its needs (or override the needs-skip of its OWN gating guard),
    skip the none row, or scope the auto-merge job to a PR."""

    flat = cond.replace(" ", "")
    if flat in _PUSH_WAIT:
        return True
    # linux (issue #2285): `always()` overrides GitHub's default needs-skip so a guard that reds on
    # a PR-BODY text gate does not cancel the code-verification fan-out; the `needs['ci-images']`
    # half still stops the call on a genuine image-build FAILURE. This runs the call MORE (it never
    # skips in a normal green push), so it is the opposite of the skip-condition this family bans.
    if flat == "${{always()&&needs['ci-images'].result!='failure'}}":
        return True
    # engine-image: the none placeholder builds nothing
    if flat == "${{matrix.engine!='none'}}":
        return True
    # engine-published-test: push + the image job succeeded (the none row is a step if:)
    if (flat.startswith("${{!cancelled()&&github.event_name=='push'")
            and "needs.engine-image.result=='success'" in flat):
        return True
    # auto-merge is no longer a job in ci.yml (issue #493): a `pull_request` run from a fork receives no
    # repository secrets, so the job reported green while merging nothing (#481). It is a `workflow_run`
    # workflow now (`.github/workflows/auto-merge.yml`), and no job here is scenario-scoped any more.
    return False


def test_no_ci_step_or_job_is_skipped():
    """No job or step in ci.yml / the pipelines / published.yml carries a condition that
    skips it in a normal push run with engines to build: OS- or matrix-specific work is
    decided inside make. A PR that changes no engine params emits one `none` row
    (issue #107, run 38105450418): GitHub fails a workflow whose include list is
    empty before the job if: is evaluated. That row is skipped and builds nothing."""

    # Given every workflow
    files = ("ci.yml", "pipeline.yml")
    wf = {f: _jobs(f) for f in files}

    # When every job-level and step-level if: is collected
    job_ifs = {(f, n): j["if"] for f, jobs in wf.items() for n, j in jobs.items() if "if" in j}
    step_ifs = {(f, n, st.get("name") or st.get("uses")): st["if"]
                for f, jobs in wf.items() for n, j in jobs.items() for st in j.get("steps", []) if "if" in st}

    # Then a job only waits for its needs, or skips the none placeholder row
    for key, cond in job_ifs.items():
        assert _job_if_allowed(cond), (key, cond)

    # And a step only runs after a failed one, is Linux-only Docker, is the macOS
    # openspec CLI, or skips the none placeholder row (matrix is illegal in a job if:)
    for key, cond in step_ifs.items():
        # `matrix.backend != 'none'` is the published family's placeholder row (#844): the exact twin of
        # `matrix.engine != 'none'` that #828 gave the engine family. It skips a ROW, never a job, so
        # every check name still reports and the row's own first step prints why it installed nothing.
        # The `row` conditions are the same shape for `pipeline.yml`'s top-tier stage (#859): its ONE
        # matrix axis comes from `make ci-slow-rows`, so a row a pull request does not schedule runs no
        # make target — and, combined with the OS condition, the docker step stays Linux-only on a row
        # that did run (`matrix.row != 'none' && always()` is its container prune).
        # `github.event_name == 'pull_request'` is the guard's `check-pr-base` step (issue #1867):
        # the gate re-fetches LIVE origin/main and on a push-to-main the pushed commit IS main's
        # history the instant the run starts, so a fleet that advanced main reds the step on phantom
        # base-staleness (foreign commits (0), content IS on main). It is judged only for PRs, and is
        # skipped on push — a push cannot be a branch cut from another PR, which is the #845 case the
        # gate exists to catch. This condition gates the RUNNERS of the step, never a row or job.
        assert cond in ("${{ !cancelled() }}", "always()", "runner.os == 'Linux'", "runner.os == 'macOS'",
                        "${{ matrix.engine != 'none' }}", "${{ matrix.backend != 'none' }}",
                        "matrix.row != 'none'",
                        "matrix.row != 'none' && runner.os == 'Linux'",
                        "matrix.row != 'none' && always()",
                        "github.event_name == 'pull_request'"), key

    # And the OS / matrix decisions live in make: ci-free-disk and test-engine-stage
    mk = makefiles_text(REPO)
    assert re.search(r"^ci-free-disk:", mk, re.M) and re.search(r"^test-engine-stage:", mk, re.M)
    stage = mk.split("\ntest-engine-stage:", 1)[1].split("\n\n", 1)[0]
    assert "serve)  $(MAKE) test-engine-image " in stage and "detect) $(MAKE) test-engine-image " in stage
    assert "$(MAKE) test-engine ENGINE=" in stage


def test_the_agent_image_publishes_amd64_only(tmp_path):
    """The agent image builds Hermes at build time; under arm64 emulation that took >900s and the
    multi-arch publish died mid-install. The bots run on amd64 runners, so it publishes amd64."""
    import ci_images as ci
    assert ci.platforms("agent") == "linux/amd64"
    assert ci.platforms("test") == ci.PLATFORMS, "every other image keeps both platforms"
    assert ci.platforms("openspec") == ci.PLATFORMS

    env, log = _fake_docker(tmp_path, published=False, cache_published=True)
    r = _ci_images(env, "publish", "agent")
    assert r.returncode == 0, r.stdout + r.stderr
    b = next(c for c in _calls(log) if c.startswith("buildx build"))
    assert "--platform linux/amd64" in b, b
    assert "linux/arm64" not in b, "no arm64 consumer exists for the agent image"


def test_a_normal_image_still_publishes_both_platforms(tmp_path):
    """The override must not leak: the test image still publishes both arches."""
    env, log = _fake_docker(tmp_path, published=False, cache_published=True)
    r = _ci_images(env, "publish", "test")
    assert r.returncode == 0, r.stdout + r.stderr
    b = next(c for c in _calls(log) if c.startswith("buildx build"))
    assert "--platform linux/amd64,linux/arm64" in b, b


# ---------------------------------------------------------------------------
# pushcheck (publish-agent-image.yml, BEFORE the build — issue #335)
# ---------------------------------------------------------------------------
_DENIED = '{"errors":[{"code":"DENIED","message":"denied: requested access to the resource is denied"}]}'


def _stub_registry(token_status: int = 200,
                   upload_status: int = 202) -> tuple[str, list, http.server.ThreadingHTTPServer]:
    """A stand-in GHCR. Records (method, path, authorization) for every request it answers.

    The pre-flight makes exactly two: the push-scoped token exchange, then the empty blob upload.
    """
    seen: list[tuple[str, str, str]] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:   # keep pytest's output clean
            pass

        def _answer(self, status: int, payload) -> None:
            raw = (payload if isinstance(payload, str) else json.dumps(payload)).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            seen.append((self.command, self.path, self.headers.get("Authorization", "")))
            self._answer(token_status, {"token": "stub-token"} if token_status == 200 else _DENIED)

        def do_POST(self):
            seen.append((self.command, self.path, self.headers.get("Authorization", "")))
            self._answer(upload_status, "" if upload_status < 300 else _DENIED)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_address[1]}", seen, srv


def _pushcheck(env: dict, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(REPO / "scripts" / "ci_images.py"), "pushcheck", *args],
                          env=env, capture_output=True, text=True, timeout=60)


def test_pushcheck_asks_for_a_push_token_then_does_an_empty_upload():
    """The shape the pre-flight must have: a push-scoped token for the package the publish writes,
    then the cheapest real write there is — an empty blob upload, carrying no data."""

    # Given a stub registry that accepts the token exchange and the upload
    base, seen, srv = _stub_registry()
    try:
        env = {**os.environ, "LLGENIE_REGISTRY": base, "GHCR_TOKEN": "s3cret",
               "GHCR_USER": "asimov-agent"}

        # When the pre-flight runs for the agent package
        r = _pushcheck(env, "agent")

        # Then it exits 0 and asked for a token scoped to push exactly that package
        assert r.returncode == 0, r.stdout + r.stderr
        method, path, auth = seen[0]
        assert method == "GET" and path.startswith("/token?")
        assert "service=127.0.0.1" in path and "scope=repository:llgenie/agent:push" in path
        assert base64.b64decode(auth.split()[1]).decode() == "asimov-agent:s3cret"
        assert "may push" in r.stdout

        # And the write it initiated is the EMPTY upload, with the token it was just given
        assert seen[1] == ("POST", "/v2/llgenie/agent/blobs/uploads/", "Bearer stub-token")
    finally:
        srv.shutdown()


def test_pushcheck_fails_when_the_credential_may_not_push():
    """A denial is the whole point: it must exit non-zero and surface the registry's own message,
    not be swallowed into a green step that then burns the build."""

    # Given a registry that grants the token but refuses the upload
    base, seen, srv = _stub_registry(upload_status=403)
    try:
        env = {**os.environ, "LLGENIE_REGISTRY": base, "GHCR_TOKEN": "s3cret"}

        # When the pre-flight runs
        r = _pushcheck(env, "agent")

        # Then it fails loudly, quoting the registry, and never reports success
        assert r.returncode == 1
        assert "CANNOT push" in r.stderr and "denied:" in r.stderr
        assert "may push" not in r.stdout
        assert len(seen) == 2, seen
    finally:
        srv.shutdown()


def test_pushcheck_reports_a_refused_token():
    """A credential the registry will not even issue a push token for is the same verdict, one step
    earlier — and no upload may be attempted without the token."""

    # Given a registry that refuses the token exchange
    base, seen, srv = _stub_registry(token_status=403)
    try:
        env = {**os.environ, "LLGENIE_REGISTRY": base, "GHCR_TOKEN": "s3cret"}

        # When the pre-flight runs
        r = _pushcheck(env, "agent")

        # Then it names the refusal and stops
        assert r.returncode == 1
        assert "refused a push-scoped token" in r.stderr and "denied:" in r.stderr
        assert len(seen) == 1, "no upload is attempted without a token"
    finally:
        srv.shutdown()


def test_pushcheck_names_the_credential_it_probed():
    """A refusal must say WHICH token was refused (issue #5006): the lane went red on
    `write_package` and the log did not identify the principal, so the fix had to be guessed."""

    # Given a registry that grants the token and accepts the upload
    base, seen, srv = _stub_registry()
    try:
        env = {**os.environ, "LLGENIE_REGISTRY": base, "GHCR_TOKEN": "owner-pat",
               "GITHUB_TOKEN": "job-token"}

        # When the pre-flight runs, GHCR_TOKEN wins
        r = _pushcheck(env, "agent")
        assert r.returncode == 0, r.stdout + r.stderr
        assert "the credential from GHCR_TOKEN may push" in r.stdout

        # And when only the job token is present, the verdict names that one instead
        env2 = {k: v for k, v in env.items() if k != "GHCR_TOKEN"}
        env2["GITHUB_TOKEN"] = "job-token"
        r2 = _pushcheck(env2, "agent")
        assert r2.returncode == 0, r2.stdout + r2.stderr
        assert "the credential from GITHUB_TOKEN may push" in r2.stdout

        # And a refusal carries the same attribution
        srv2 = None
        base2, _seen2, srv2 = _stub_registry(upload_status=403)
        try:
            r3 = _pushcheck({**os.environ, "LLGENIE_REGISTRY": base2, "GHCR_TOKEN": "owner-pat"}, "agent")
            assert r3.returncode == 1
            assert "the credential from GHCR_TOKEN CANNOT push" in r3.stderr
        finally:
            srv2.shutdown()
    finally:
        srv.shutdown()


def test_pushcheck_without_a_credential_fails_before_any_request():
    """A run with no credential must say so — not discover it at the push, after the build."""

    # Given no token in the environment
    env = {k: v for k, v in os.environ.items() if k not in ("GHCR_TOKEN", "GITHUB_TOKEN")}
    env["LLGENIE_REGISTRY"] = "http://127.0.0.1:1"     # nothing listens: any request would error

    # When the pre-flight runs
    r = _pushcheck(env, "agent")

    # Then it fails with the reason, and the registry is never contacted
    assert r.returncode == 1
    assert "no credential" in r.stderr


def test_pushcheck_fails_with_a_sentence_when_the_registry_is_unreachable():
    """A network failure is a failure too — and it must read as one, not as a traceback that hides
    which registry the step could not reach."""

    # Given a registry address nothing is listening on
    env = {**os.environ, "LLGENIE_REGISTRY": "http://127.0.0.1:1", "GHCR_TOKEN": "s3cret"}

    # When the pre-flight runs
    r = _pushcheck(env, "agent")

    # Then it fails with a sentence naming what it could not reach
    assert r.returncode == 1
    assert "could not reach" in r.stderr and "http://127.0.0.1:1" in r.stderr
    assert "Traceback" not in r.stderr


def test_the_push_check_targets_the_package_the_publish_writes(monkeypatch):
    """<registry>/llgenie/<name> — the owner in the registry is part of the package path, and GHCR
    carries no scheme of its own."""
    import ci_images

    monkeypatch.setenv("LLGENIE_REGISTRY", "ghcr.io/asimov-agent")
    assert ci_images.package("agent") == ("https://ghcr.io", "asimov-agent/llgenie/agent")


def test_pushcheck_defaults_to_the_registry_owner_and_targets_its_package():
    """With no GHCR_USER, the Basic user is the registry's owner segment — the account the workflow's
    own `docker login -u ${{ github.repository_owner }}` uses — and the owner is part of the package
    path the upload targets."""

    # Given a registry that names an owner and no GHCR_USER in the environment
    base, seen, srv = _stub_registry()
    try:
        env = {k: v for k, v in os.environ.items() if k not in ("GHCR_USER", "GITHUB_ACTOR")}
        env.update({"LLGENIE_REGISTRY": f"{base}/asimov-agent", "GHCR_TOKEN": "s3cret"})

        # When the pre-flight runs
        r = _pushcheck(env, "agent")

        # Then it pushes as the owner, against the owner's package
        assert r.returncode == 0, r.stdout + r.stderr
        assert base64.b64decode(seen[0][2].split()[1]).decode() == "asimov-agent:s3cret"
        assert seen[1][1] == "/v2/asimov-agent/llgenie/agent/blobs/uploads/"
    finally:
        srv.shutdown()


def test_the_publish_job_proves_the_push_before_it_builds():
    """The pre-flight is a step of publish-agent-image.yml, before the publish it protects, wired to
    the target and handed the credential the job logs in with."""

    # Given the publish job's steps and the Makefile
    steps = _jobs("publish-agent-image.yml")["publish"]["steps"]
    mk = makefiles_text(REPO)

    # When the pre-flight step and the publish step are located
    runs = [st.get("run", "") or "" for st in steps]
    i_check = next(i for i, r in enumerate(runs) if "make agent-image-push-check" in r)
    i_publish = next(i for i, r in enumerate(runs) if "make publish-agent-image" in r)

    # Then the check precedes the build and is handed the credential the login step uses
    assert i_check < i_publish, "the pre-flight must run BEFORE the expensive build"
    assert "GHCR_TOKEN" in yaml.safe_dump(steps[i_check]), "the step must pass the credential"

    # And the target exists, is .PHONY, and drives the pushcheck sub-command
    assert re.search(r"^agent-image-push-check:", mk, re.M)
    assert "agent-image-push-check" in mk.split("\n.PHONY:", 1)[1].split("\n\n", 1)[0]
    assert re.search(r"^agent-image-push-check:.*\n.*\n\tpython3 scripts/ci_images\.py pushcheck agent",
                     mk, re.M)


def test_the_agent_publish_logs_in_with_the_credential_its_push_check_proves():
    """One credential, named once (issue #413).

    `publish-agent-image.yml` used to log in with `secrets.BUMP_TOKEN` while proving the push with the
    same PAT — and that PAT carries no `write:packages`, so the job's own pre-flight refused it
    (`403 DENIED … does not match expected scopes`, run 39420414201). The sibling path that DOES publish
    (`ci.yml::ci-images` → `llgenie/test`) logs in with `secrets.GITHUB_TOKEN` and `packages: write`.

    This locks the pair: whatever secret the login step names, the push-check step is handed the same
    one, and it is the credential the working publish path uses — never the owner PAT.
    """

    # Given the publish workflow's login and pre-flight steps
    steps = _jobs("publish-agent-image.yml")["publish"]["steps"]
    login = next(st for st in steps if "docker login ghcr.io" in (st.get("run", "") or ""))
    check = next(st for st in steps if "make agent-image-push-check" in (st.get("run", "") or ""))

    # When  the secret each one names is read
    login_secret = re.search(r"secrets\.([A-Z_]+)", login["run"]).group(1)
    check_secret = re.search(r"\$\{\{\s*secrets\.([A-Z_]+)\s*\}\}", check["env"]["GHCR_TOKEN"]).group(1)

    # Then  the login and the check agree, and it is GITHUB_TOKEN (the credential ci.yml publishes with)
    assert login_secret == check_secret, (
        f"the job logs in with secrets.{login_secret} but proves secrets.{check_secret}"
    )
    assert login_secret == "GITHUB_TOKEN", (
        "the owner PAT has no write:packages; ci.yml publishes llgenie/test with GITHUB_TOKEN"
    )
    assert "github.actor" in login["run"], "log in as the account the token belongs to (ci.yml's shape)"

    # And the job declares the permission that credential needs
    workflow = yaml.safe_load((WF / "publish-agent-image.yml").read_text())
    assert workflow["permissions"]["packages"] == "write"


# ---------------------------------------------------------------------------
# the agent source stamp (issue #2968)
# ---------------------------------------------------------------------------
def test_agent_publish_stamps_the_source_label(tmp_path):
    """The agent's `buildx build` stamps the tree's content hash into the image as
    `llgenie.agent.source` — the same 12 hex the image is tagged with — so a resolved
    image can be PROVEN built from the checkout that pulled it (issue #2968)."""
    import ci_images

    env, log = _fake_docker(tmp_path, published=False)
    expected = ci_images.tag("agent")

    r = _ci_images(env, "publish", "agent")
    assert r.returncode == 0, r.stdout + r.stderr
    builds = [c for c in _calls(log) if c.startswith("buildx build")]
    assert len(builds) == 1, _calls(log)
    b = builds[0]
    assert f"--label llgenie.agent.source={expected}" in b, b
    assert f"-t ghcr.io/asimov-agent/llgenie/agent:{expected}" in b, b


def test_agent_local_build_stamps_the_source_label(tmp_path):
    """`ensure agent` falls back to a local build when the floating :latest cannot be
    pulled — the fallback stamps the same label, so locally built images pass the same
    source-check (issue #2968)."""
    import ci_images

    env, log = _fake_docker(tmp_path, published=False)
    expected = ci_images.tag("agent")

    r = _ci_images(env, "ensure", "agent")
    assert r.returncode == 0, r.stdout + r.stderr
    builds = [c for c in _calls(log) if c.startswith("build ")]
    assert len(builds) == 1, _calls(log)
    b = builds[0]
    assert "-t llgenie/agent:latest" in b, b
    assert f"--label llgenie.agent.source={expected}" in b, b


def test_source_check_accepts_the_matching_stamp(tmp_path):
    """The resolved image's label equals the tree's hash: the check passes, printing
    the matching hash, and reads it with `docker inspect` (never a build)."""
    import ci_images

    expected = ci_images.tag("agent")
    env, log = _fake_docker(tmp_path, published=True, inspect_out=expected)

    r = _ci_images(env, "source-check", "agent")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "OK" in r.stdout and expected in r.stdout, r.stdout
    assert any(c.startswith("inspect ") for c in _calls(log)), _calls(log)


def test_source_check_names_an_unlabeled_image_as_stale(tmp_path):
    """Every agent image published before the stamp carries no label — the check names
    that stale state and the remedy dispatch (issue #2935), which is exactly the state
    the 2026-11-20 issue-bot failures proved (issue #2968)."""
    import ci_images

    env, _ = _fake_docker(tmp_path, published=True, inspect_out="<no value>")

    r = _ci_images(env, "source-check", "agent")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "STALE" in r.stderr and "2935" in r.stderr, r.stderr
    assert ci_images.tag("agent") in r.stderr, r.stderr


def test_source_check_names_a_stamp_from_a_different_tree(tmp_path):
    """A label present but different from the tree's hash names BOTH hashes and the
    remedy — the published :latest lags this checkout's agent wiring (issue #2968)."""
    import ci_images

    env, _ = _fake_docker(tmp_path, published=True, inspect_out="0123456789ab")

    r = _ci_images(env, "source-check", "agent")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "0123456789ab" in r.stderr and ci_images.tag("agent") in r.stderr, r.stderr
    assert "2935" in r.stderr, r.stderr


def test_agent_leg_source_check_precedes_the_routing_smoke():
    """The composite agent-leg runs `make agent-image-source-check` in the preflight
    BEFORE `make hermes-smoke`, under the same `routing_smoke` guard the smoke has:
    a stale image now fails at job start and never reaches the smoke that used to die
    cryptically (issue #2968)."""
    action = yaml.safe_load((REPO / ".github" / "actions" / "agent-leg" / "action.yml").read_text())
    runs = [(i, s.get("run", ""), s.get("if", "")) for i, s in enumerate(action["runs"]["steps"])]
    sc = [x for x in runs if "agent-image-source-check" in x[1]]
    smoke = [x for x in runs if re.search(r"\bmake hermes-smoke\b", x[1])]
    assert len(sc) == 1, runs
    assert len(smoke) == 1, runs
    assert sc[0][0] < smoke[0][0], (sc, smoke)
    assert sc[0][2] == "inputs.phase == 'preflight' && inputs.routing_smoke == 'true'", sc
    # The target wraps the CLI verb (declared in the gates domain: mk/gates.mk, since
    # mk/agents.mk is pinned to the #2676 split roster)
    assert "python3 scripts/ci_images.py source-check agent" in (REPO / "mk" / "gates.mk").read_text()


# ---------------------------------------------------------------------------
# the merge that changes the agent wiring publishes the image (issue #5915)
# ---------------------------------------------------------------------------
def _agent_publish_workflow() -> dict:
    return yaml.safe_load((WF / "publish-agent-image.yml").read_text())


def _agent_publish_trigger() -> dict:
    """`on:` parses as the boolean True in YAML; take whichever key the parser used."""
    wf = _agent_publish_workflow()
    on = wf.get("on", wf.get(True))
    assert isinstance(on, dict), on
    return on


def test_agent_publish_triggers_on_a_merge_to_main():
    """Nothing scheduled this lane, so `:latest` aged until a human dispatched it and every
    agent leg reddened on the stale image (issue #5915). The merge is the trigger now."""
    # Given  the publish lane's trigger block
    on = _agent_publish_trigger()

    # When  the push trigger is read
    push = on.get("push")

    # Then  a push to main carries a path filter, and the human override is still there
    assert push, "the lane must react to a merge, not only to a dispatch (issue #5915)"
    assert push["branches"] == ["main"], push
    assert push["paths"], "the trigger must be path-filtered, not every merge to main"
    assert "workflow_dispatch" in on, "the dispatch override stays (issue #2935)"

    # And  the workflow header says the same thing the trigger does
    header = (WF / "publish-agent-image.yml").read_text().split("jobs:")[0]
    assert "workflow_dispatch ONLY" not in header, "the header must not claim dispatch-only"
    assert "merge to `main`" in header, header[:400]


def test_agent_publish_paths_are_exactly_the_agent_tag_inputs():
    """The filter cannot drift from `tag('agent')`: a file that changes the agent image's hash
    but sits outside the filter leaves the published image stale, which is the bug (issue #5915)."""
    import fnmatch
    import ci_images

    # Given  every file the agent's content hash is computed from
    changed = [p.relative_to(ci_images.REPO).as_posix() for p in ci_images.inputs("agent")]
    globs = _agent_publish_trigger()["push"]["paths"]

    # When  each is matched against the trigger's paths
    missing = [p for p in changed if not any(fnmatch.fnmatch(p, g) for g in globs)]

    # Then  every one is covered, and there is no blanket glob hiding a gap
    assert not missing, f"outside the filter but inside the hash: {missing}"
    assert "**" not in globs, "a catch-all would trigger a publish on every merge"


def test_an_unrelated_merge_is_outside_the_agent_publish_filter():
    """A merge that changes no agent wiring must not spend an image build (issue #5915)."""
    import fnmatch

    # Given  the trigger's paths filter
    globs = _agent_publish_trigger()["push"]["paths"]

    # When  files that touch neither the agent Dockerfile nor its scripts/tree are matched
    unrelated = ["README.md", "scripts/audit_acceptance_ticks.py", "mk/gates.mk",
                 "tests/test_ci_images.py", "data/unsupported-engines.json"]

    # Then  none of them matches, so the lane stays closed for that merge
    for path in unrelated:
        assert not any(fnmatch.fnmatch(path, g) for g in globs), path


def test_the_publish_lane_builds_on_a_base_it_publishes_first():
    """The agent tag hashes the test image's tag, so a merge that triggers this lane also
    triggers ci.yml's ci-images job in parallel: the base must be published before the agent
    build resolves `FROM` (issue #5915)."""
    # Given  the publish job's steps
    steps = _jobs("publish-agent-image.yml")["publish"]["steps"]
    runs = [(i, st.get("run", "") or "") for i, st in enumerate(steps)]

    # When  the base publish and the agent publish are located
    base = next(i for i, r in runs if r.strip() == "make publish-ci-images")
    agent = next(i for i, r in runs if r.startswith("make publish-agent-image"))

    # Then  the base is published before the agent build, after the credential pre-flight
    check = next(i for i, r in runs if "make agent-image-push-check" in r)
    assert check < base < agent, runs

    # And  the target really exists so the step is a repo gate, not inline shell
    assert re.search(r"^publish-ci-images:", makefiles_text(REPO), re.M)


def test_the_guard_still_precedes_a_merge_triggered_publish():
    """The new trigger brings a merge actor to a privileged lane: the guard still runs first,
    reads the actor of the event, and the publish still names its own credential (#335/#413)."""
    # Given  the lane's jobs
    wf = _agent_publish_workflow()
    guard, publish = wf["jobs"]["guard"], wf["jobs"]["publish"]

    # When  the guard's env and the publish job's dependencies are read
    env = yaml.safe_dump(guard["steps"][0]["env"])

    # Then  the merge's actor is checked before any secret is used, and publish needs the guard
    assert "github.actor" in env and "github.triggering_actor" in env, env
    assert "guard" in publish["needs"], publish["needs"]
    assert wf["permissions"]["packages"] == "write", wf["permissions"]


# ---------------------------------------------------------------------------
# the landing firing: a trigger cannot fire on the push that adds it (issue #6153)
# ---------------------------------------------------------------------------
def test_agent_publish_fires_on_every_landing_of_the_main_pipeline():
    """The #5915 push trigger never produced a run (45 dispatches, zero pushes): a workflow
    cannot be fired by the very push that adds its trigger, so the lane must be fired by the
    landing itself (#6153)."""
    # Given  the publish lane's trigger block
    on = _agent_publish_trigger()

    # When  the landing firing is read
    firing = on.get("workflow_run")

    # Then  it names the main pipeline, its branch, and the completed event type
    assert firing, "a path-filtered push alone cannot prove the lane ever fires (#6153)"
    assert firing["workflows"] == ["CI"], firing
    assert firing["branches"] == ["main"], firing
    assert firing["types"] == ["completed"], firing


def test_agent_publish_is_clocked_by_nothing_and_keeps_the_dispatch_override():
    """The firing is an event, never a clock (#2701), and the human override stays (#2935)."""
    # Given  the publish lane's trigger block
    on = _agent_publish_trigger()

    # When  its keys are enumerated
    keys = sorted(on)

    # Then  no schedule exists and the dispatch override is still there
    assert "schedule" not in keys, keys
    assert "workflow_dispatch" in on, keys


def test_the_header_names_every_trigger_the_lane_carries():
    """A header that promises less than the trigger carries is the drift that let `:latest`
    age unnoticed (#6153)."""
    # Given  the workflow text above the jobs
    header = (WF / "publish-agent-image.yml").read_text().split("jobs:")[0]

    # When  the trigger surface is read against the trigger block
    on = _agent_publish_trigger()

    # Then  every trigger in the block is named in the header
    assert "landing onto `main`" in header, header[:400]
    assert "workflow_run" in on and "landing" in header, header[:400]
    assert "workflow_dispatch" in header, header[:400]


def test_a_landing_firing_defers_when_the_agent_hash_is_already_published(tmp_path):
    """Firing on every landing is only affordable because an unchanged hash costs a lookup and
    a retag, never a build (#5915 idempotence, measured cost of #6153)."""
    import ci_images

    # Given  a registry that already carries the agent's content-hash tag
    env, log = _fake_docker(tmp_path, published=True)

    # When  publish agent runs on that firing
    r = _ci_images(env, "publish", "agent")

    # Then  nothing is built, the run succeeds, and :latest is moved onto the published hash
    assert r.returncode == 0, r.stdout + r.stderr
    calls = _calls(log)
    assert not any(c.startswith("buildx build") for c in calls), calls
    assert "already published" in r.stdout, r.stdout
    latest = ci_images.latest_ref("agent")
    assert any(c.startswith(f"buildx imagetools create -t {latest}") for c in calls), calls


def test_the_guard_still_precedes_a_landing_fired_publish():
    """A landing firing brings an actor to a privileged lane: the guard still runs first, and
    a landing whose own pipeline failed publishes nothing (#6153)."""
    # Given  the lane's jobs
    wf = _agent_publish_workflow()
    guard, publish = wf["jobs"]["guard"], wf["jobs"]["publish"]

    # When  the firing condition and the job ordering are read
    condition = guard.get("if", "")

    # Then  the guard is a requirement of the publish, and a failed upstream run is filtered out
    assert "guard" in publish["needs"], publish["needs"]
    assert "workflow_run.conclusion" in condition, condition
    assert "success" in condition, condition
