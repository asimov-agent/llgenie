"""Every engine stage that pulls an upstream base refreshes its distro snapshot (issue #4984).

`apt-get install` never upgrades a package the base image already shipped, so a generated
Dockerfile that starts from `nvidia/cuda:…` or `rocm/pytorch:…` re-ships the apt snapshot that
image baked in: measured 2026-12-05, 329 open issues name `linux-libc-dev` and the four shared
`containers/engines/base/Dockerfile.*` were the only places running `apt-get upgrade`. The gate
reads the committed Dockerfiles; no container is built and no registry is touched.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from scripts import check_engine_distro_refresh as gate
from scripts import engine_image, engine_skills as es

REPO = Path(__file__).resolve().parents[1]
DOCKERFILES = REPO / "containers" / "engines" / "dockerfiles"
REFRESH = "apt-get upgrade"


def test_every_generated_dockerfile_refreshes_the_distro():
    # Given every committed engine Dockerfile
    files = sorted(DOCKERFILES.glob("*/Dockerfile.*"))
    assert files, "there are no engine Dockerfiles for the gate to read"
    # When the gate walks them stage by stage
    findings = [f for path in files for f in gate.check(path)]
    # Then no apt stage on an upstream base installs without upgrading first
    assert not findings, "\n".join(findings)


def test_rendering_a_cell_emits_the_refresh_before_its_install():
    # Given a cell that builds straight off an upstream base (vllm/cuda)
    params = engine_image.load_params("vllm")
    # When its Dockerfile is rendered
    text = es.render_dockerfile(params, "cuda")
    # Then the refresh layer precedes the install layer, so the distro is current before
    # anything is added on top of it
    assert REFRESH in text
    assert text.index(REFRESH) < text.index("apt-get install")


def test_the_refresh_layer_moves_the_published_tag():
    # Given a cell whose committed Dockerfile carries the refresh
    params = engine_image.load_params("llama.cpp")
    path = REPO / "containers/engines/dockerfiles/llama.cpp/Dockerfile.cuda"
    committed = path.read_bytes()
    assert REFRESH.encode() in committed
    # When the same cell is hashed without the refresh layer
    stripped = b"\n".join(line for line in committed.splitlines() if REFRESH not in line.decode())
    with_refresh = hashlib.sha256(es._image_inputs(params, "cuda", dockerfile=committed)).hexdigest()[:8]
    without = hashlib.sha256(es._image_inputs(params, "cuda", dockerfile=stripped)).hexdigest()[:8]
    # Then the tag differs: the bump is a rebuild, not a comment (issue #5012)
    assert with_refresh != without


def test_the_gate_reds_a_dockerfile_without_the_refresh():
    # Given a stage that installs from apt on an upstream base and never upgrades
    missing = ("FROM nvidia/cuda:13.5.0-devel-ubuntu24.04@sha256:" + "a" * 64 + "\n"
               "USER root\nRUN apt-get update && apt-get install -y --no-install-recommends curl\n")
    # When the gate reads it, and the same stage with the refresh added
    fresh = missing.replace("RUN apt-get update && apt-get install",
                            "RUN apt-get update && apt-get upgrade -y\nRUN apt-get install")
    # Then the first is a finding and the second is not
    assert gate.findings(missing, "Dockerfile.cuda")
    assert not gate.findings(fresh, "Dockerfile.cuda")


def test_a_stage_built_on_our_own_base_is_exempt():
    # Given a stage whose base already upgrades its distro (the shared toolchain base)
    text = ("FROM llgenie/base-cuda:1234567890 AS build\nUSER root\n"
            "RUN apt-get update && apt-get install -y --no-install-recommends cmake\n")
    # When the gate reads it
    # Then it is not a finding — the base's own layer did the upgrade
    assert not gate.findings(text, "Dockerfile.cuda")


def test_the_committed_base_renderers_upgrade_their_distro():
    # Given each shared toolchain base
    # When it is rendered
    for backend in es.CONTAINER_BACKENDS:
        text = es.render_base_dockerfile(backend)
        # Then the upgrade runs before the install, in one layer
        assert REFRESH in text and text.index(REFRESH) < text.index("apt-get install")
