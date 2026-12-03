"""The server-variant matrices run prism and stock pairs as separate jobs.

Locks the OpenSpec scenarios in
openspec/changes/feat-server-clone-build/specs/llama-server-build/spec.md
under "CI builds every tree x backend variant the runner supports, in parallel".
Run 36288948408 built the four Linux variants as steps of one job and was
cancelled during stock CUDA after the 100-minute job cap.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
from conftest import makefiles_text  # noqa: E402  (the include-resolving Makefile reader)
CI = REPO / ".github" / "workflows" / "ci.yml"

LINUX_PAIRS = {
    ("server-build-prism-cpu", "prism", "cpu"),
    ("server-build-prism-cuda", "prism", "cuda"),
    ("server-build-upstream-cpu", "upstream", "cpu"),
    ("server-build-upstream-cuda", "upstream", "cuda"),
}


PIPELINE = REPO / ".github" / "workflows" / "pipeline.yml"


def _workflow() -> dict:
    loaded = yaml.safe_load(CI.read_text())
    assert isinstance(loaded, dict)
    return loaded


def _pipeline() -> dict:
    """The jobs the Linux pipeline runs (pipeline.yml; there is no macOS caller since #870)."""
    loaded = yaml.safe_load(PIPELINE.read_text())
    assert isinstance(loaded, dict)
    return loaded


def _cells(job: dict) -> set[tuple[str, str, str]]:
    include = job["strategy"]["matrix"]["include"]
    return {(row["name"], row["tree"], row["backend"]) for row in include}


def test_linux_prism_and_stock_variants_are_engine_image_jobs():
    """prism+cpu/cuda and upstream+cpu/cuda now run as engine images, each from its own
    base image, in parallel, in the engine-build producer (issue #614 / #1027)."""

    import scripts.engine_image as ei

    # Given the engine-build workflow and the generated engine matrix
    eb = yaml.safe_load((REPO / ".github/workflows/engine-build.yml").read_text())["jobs"]
    build = eb["build"]
    rows = {(r["engine"], r["variant"]) for r in ei.matrix(ci=True)}

    # When the Linux variants are looked up
    # Then each tree x backend is an engine row and the old in-container job is gone
    assert "server-variants" not in eb
    assert {("llama.cpp-prism", "cpu"), ("llama.cpp", "cpu"), ("llama.cpp", "cuda")} <= rows
    # the disabled images (issue #103) are not engine rows
    assert not rows & set(ei.DISABLED)
    # the producer builds the whole committed set in parallel, never fail-fast
    assert build["strategy"]["fail-fast"] is False
    assert build["strategy"]["max-parallel"] >= 10


def _run_scripts(job: dict) -> str:
    return "\n".join(step.get("run") or "" for step in job["steps"])


def test_every_variant_runs_a_test_stage_on_the_openai_api():
    """cpu images serve the 0.5B model and answer on /v1; GPU images start and run detect."""

    import scripts.engine_image as ei

    # Given the engine-build workflow and the engine matrix
    eb = yaml.safe_load((REPO / ".github/workflows/engine-build.yml").read_text())["jobs"]
    build_steps = _run_scripts(eb["build"])
    rows = ei.matrix(ci=True)

    # When the test stages are read
    # Then every image row has a test (serve on cpu, detect on GPU)
    # one step for every image (no skipped step): make picks serve or detect from matrix.test
    assert "make test-engine-stage ENGINE=${{ matrix.engine }} ARCH=${{ matrix.variant }} TEST=${{ matrix.test }}" in build_steps
    stage = makefiles_text(REPO).split("\ntest-engine-stage:", 1)[1].split("\n\n", 1)[0]
    assert "$(MAKE) test-engine ENGINE=" in stage and "$(MAKE) test-engine-image ENGINE=" in stage
    assert all(r["test"] in ("serve", "detect") for r in rows)
    assert {r["test"] for r in rows if r["engine"].startswith("llama.cpp") and r["variant"] == "cpu"} == {"serve"}
    assert {r["test"] for r in rows if r["variant"] in ("cuda", "rocm", "vulkan")} == {"detect"}

def test_variant_build_streams_its_log():
    """The CUDA compile is visible in CI instead of discarded."""

    # Given the Makefile build-variant recipe
    text = makefiles_text(REPO)
    start = text.index("build-variant:")
    recipe = text[start:text.index("\n# Serve an already-built", start)]

    # When the recipe is read
    # Then the build script's output is teed through, not dropped
    assert "tee /tmp/llgenie_srv_build.log" in recipe
    assert "2>/dev/null | tail" not in recipe
    script = (REPO / "scripts" / "build_llama_server.sh").read_text()
    assert "building llama-server" in script
    assert "--verbose" not in script
    assert 'parallel jobs:' in script
    assert '-j"$CPUS"' in script


def test_linux_variants_use_their_base_images():
    """Both llama.cpp variants compile on the shared CUDA base and ship on the CUDA runtime
    image (issue #615: no prebuilt engine binary in any llama.cpp variant)."""

    import scripts.engine_skills as es

    # Given the generated Dockerfiles for the Linux variants
    up = es.dockerfile_path("llama.cpp", "cuda").read_text()
    prism = es.dockerfile_path("llama.cpp-prism", "cuda").read_text()
    base = (es.BASE_DIR / "Dockerfile.cuda").read_text()

    # When their bases are read
    # Then each variant runs from its own base image
    assert "FROM ghcr.io/ggml-org/llama.cpp:server-cuda" not in up
    assert f"FROM {es.base_tag('cuda')} AS build" in up
    assert f"FROM {es.base_tag('cuda')} AS build" in prism
    assert "FROM nvidia/cuda:13.0.2-runtime-ubuntu24.04" in up
    assert "FROM nvidia/cuda:13.0.2-runtime-ubuntu24.04" in prism
    assert next(line for line in base.splitlines() if line.startswith("FROM ")).startswith("FROM nvidia/cuda:"), \
        "the cuda base stage still starts from the upstream CUDA runtime, wherever the header comment ends"

def test_cuda_health_command_serves_the_model_on_cpu():
    """ubuntu-latest has no GPU, so the CUDA binary still answers on CPU."""

    # Given a CUDA-built llama-server and the 0.5B model
    import scripts.ci_health as ci_health

    # When the health check builds the launch command
    cmd = ci_health.server_command("/opt/llama-server", "/models/qwen.gguf", 8080)

    # Then the small model is loaded and --n-gpu-layers is left at llama-server's default
    assert cmd[cmd.index("-m") + 1] == "/models/qwen.gguf"
    assert "--n-gpu-layers" not in cmd


def test_metal_health_command_does_not_force_cpu_offload():
    """Metal serves the same model on the Apple GPU."""

    # Given a Metal-built llama-server and the 0.5B model
    import scripts.ci_health as ci_health

    # When the health check builds the launch command
    cmd = ci_health.server_command("/opt/llama-server", "/models/qwen.gguf", 8080)

    # Then the model is loaded and --n-gpu-layers is left unset
    assert "/models/qwen.gguf" in cmd
    assert "--n-gpu-layers" not in cmd


def test_build_script_clone_help_cuda_and_metal_contracts():
    """The shell build matches the clone, verify, and Metal scenarios."""

    # Given the build script
    script = (REPO / "scripts" / "build_llama_server.sh").read_text()

    # When its clone, verify, and metal preflight are read
    # Then a missing tree is cloned and an existing tree is fetched and reset
    assert 'git clone -b "$BRANCH"' in script
    assert 'git config --global --add safe.directory "$TREE_DIR"' in script
    assert 'git -C "$TREE_DIR" fetch origin "$BRANCH"' in script
    assert 'git -C "$TREE_DIR" checkout -B "$BRANCH"' in script
    assert '"$BINARY" --help' in script
    assert "libcudart" in script and "libcublas" in script
    assert "metal requires macOS" in script


def test_uninstall_removes_install_artifacts_and_not_repo_source():
    """make uninstall undoes make install: the launcher, llgenie.py, every engine
    start script and the llama-server shim; never repo source or other files."""

    # Given the uninstall recipe (`uninstall:` now lives behind `include mk/install.mk`,
    # #2461: the block ends at its NEXT target header, not at the ci-<job> banner; the
    # next-header search must start AFTER the header line itself -- `^` also matches at the
    # start of a mid-string window and would otherwise self-match the target's own header)
    text = makefiles_text(REPO)
    hdr = re.search(r"^uninstall:[^\n]*\n", text, re.M)
    assert hdr, "no `uninstall:` target header"
    nxt = re.search(r"^[A-Za-z0-9_.%$()/a-zA-Z0-9-]+:(?:[^=]|$)", text[hdr.end():], re.M)
    assert nxt, "no target header after `uninstall:`"
    recipe = text[hdr.start(): hdr.end() + nxt.start()]

    # When the removals are read
    # Then the launcher + llgenie.py are removed, the engine files go through the
    #      installer's --uninstall, and no source tree / repo script is deleted
    assert 'rm -f "$(LAUNCHER)" "$(BIN)/llgenie.py"' in recipe
    assert "install_engine_launchers.py --bin \"$(BIN)\" --uninstall" in recipe
    assert "PURGE_IMAGES" in recipe
    assert "rm -rf" not in recipe and "SERVER_ROOT" not in recipe.split("\n\t@", 1)[1]
    assert "scripts/llgenie_serve" not in recipe.split("rm -f", 1)[1].split("\n", 1)[0]


def test_uninstall_removes_only_what_install_wrote(tmp_path, monkeypatch):
    """--uninstall deletes the generated start scripts + shim, keeps foreign files."""

    import importlib
    import scripts.install_engine_launchers as il
    importlib.reload(il)

    # Given an install into a temp bin dir and an unrelated file there
    monkeypatch.setattr(il.ei, "_available", lambda tag: True)
    assert il.install(tmp_path, "cpu", build=False, only=["llama.cpp", "vllm"]) == 0
    (tmp_path / "llgenie-engine-mine").write_text("#!/bin/sh\necho mine\n")
    (tmp_path / "other-tool").write_text("x")
    assert (tmp_path / "llama-server").exists()

    # When uninstall runs (no engine containers running)
    monkeypatch.setattr(il.subprocess, "run", lambda *a, **k: type("R", (), {"stdout": "", "returncode": 0})())
    assert il.uninstall(tmp_path) == 0

    # Then the generated scripts and shim are gone, foreign files stay
    left = sorted(p.name for p in tmp_path.iterdir())
    assert left == ["llgenie-engine-mine", "other-tool"]

def test_install_ci_runs_make_install_and_make_uninstall():
    """The install CI job runs, inside the python test container, the real make install
    (engine images via the host docker + start scripts),
    make test-built-engine, the install tests, a "hi" through the container
    llama-server, and make uninstall."""

    # Given the test-install-ci recipe and the CI install job
    text = makefiles_text(REPO)
    hdr = re.search(r"^test-install-ci:[^\n]*\n", text, re.M)
    assert hdr, "no `test-install-ci:` target header"
    # The original span ran to the next family header (`test-top-tier:` pre-#2458) because the
    # assertions cover the chained proof in `test-uninstalled:` and `test-health-host:` too.
    # Post-#2461 that same proof ends at the `test-install-trend:` header that follows them.
    nxt = re.search(r"^test-install-trend:[^\n]*\n", text[hdr.end():], re.M)
    assert nxt, "no `test-install-trend:` header after `test-install-ci:`"
    recipe = text[hdr.start(): hdr.end() + nxt.start()]
    install = text[text.index("\ninstall:"):].split("\n", 2)[1]
    job = _run_scripts(_pipeline()["jobs"]["install"])

    # When they are read
    # Then make install builds/pulls the images and runs test-built-engine,
    #      and the recipe tests, says hi, and uninstalls every installed file
    assert "engine-launchers" in install and "test-built-engine" in install
    assert "$(ENGINE_TEST_RUN)" in recipe  # python test container + host docker socket
    assert "make install" in recipe and "make test-install-host" in recipe
    assert "make test-health-host" in recipe and "make uninstall" in recipe
    assert "llgenie-engine-*" in recipe and "scripts/llgenie_serve.py" in recipe
    assert "make ci-install" in job and "test-install-ci" not in job
    recipe = text.split("\nci-install:", 1)[1].split("\n\n", 1)[0]
    # product-only (issue #1027): ci-install installs the llgenie tool, never engines
    assert "$(MAKE) test-env" in recipe and "$(MAKE) ci-install-product" in recipe
    assert "ci-wait-engine-images" not in recipe and "ci-install-run" not in recipe
    assert "$(MAKE) ci-install-dry" in recipe and "$(MAKE) ci-install-uninstall" in recipe
    run = text.split("\nci-install-product:", 1)[1].split("\n\n", 1)[0]
    assert "$(MAKE) venv-install" in run and "$(MAKE) link" in run and "$(MAKE) smoke" in run
    assert "engine-launchers" not in run and "test-built-engine" not in run




def test_engine_build_build_job_timeout_is_matrix_aware():
    """The engine-build build job's cap is matrix-aware (issue #1818): rocm cells
    get ~360m, every other variant keeps 240m — not a flat shared wall that
    cancels the heavy vllm/rocm cell on a slow-but-legitimate build."""
    # Given the engine-build workflow
    eb = yaml.safe_load((REPO / ".github/workflows/engine-build.yml").read_text())["jobs"]
    build = eb["build"]
    # When the build job's timeout is read
    expr = build.get("timeout-minutes")
    # Then it is the matrix-aware expression (changes on variant), not a flat int
    assert isinstance(expr, str), f"timeout must be an expression, got {expr!r}"
    assert "matrix.variant" in expr, f"timeout must key on matrix.variant, got {expr!r}"

    # And evaluating it over the emitted matrix variants yields rocm=360, others=240
    import scripts.engine_image as ei
    variants = {r["variant"] for r in ei.matrix(ci=True)}
    # the branch is reachable: rocm is an emitted variant
    assert "rocm" in variants, f"matrix has no rocm row: {sorted(variants)}"
    for v in variants:
        if v == "rocm":
            assert "360" in expr, f"rocm should get 360, expr={expr!r}"
        else:
            assert "240" in expr, f"non-rocm should keep 240, expr={expr!r}"

    # The expression must be the exact single-line form (reds on any flat value)
    assert "${{ (matrix.variant == 'rocm') && 360 || 240 }}" in expr, expr
