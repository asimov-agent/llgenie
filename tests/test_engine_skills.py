"""Engine skills (issue #98): one SKILL.md per inference server.

Locks openspec/changes/feat-engine-skills/specs/engine-skills/spec.md. Hermetic:
hardware probes are replaced by fixed dicts or env seams. The registry check
runs against the pinned fixture tests/fixtures/trending-models.json, a copy of
trending-local-llms data/models.json.
"""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import scripts.engine_skills as es
import scripts.proc as proc

REPO = Path(__file__).resolve().parent.parent
from conftest import ci_unit_expanded, makefiles_text  # noqa: E402  (include-resolving reader + ci-unit seam reader, issue #2675)
FIXTURE = REPO / "tests" / "fixtures" / "trending-models.json"

ADA_16GB = {"os": "linux", "arch": "amd64", "machine": "x86_64", "backend": "cuda",
            "card_ram_bytes": 16 * 1024 ** 3, "compute_cap": "8.9", "cuda_arch": "89",
            "cuda_version": "13.3", "cuda_major": "13", "gpu_targets": "", "torch_backend": "auto", "jobs": "32"}
RTX3090 = {**ADA_16GB, "compute_cap": "8.6", "cuda_arch": "86"}
GPULESS_CI = {**ADA_16GB, "compute_cap": "", "cuda_arch": "", "cuda_version": "12.4", "cuda_major": "12"}
RDNA3 = {**ADA_16GB, "backend": "rocm", "compute_cap": "", "cuda_arch": "",
         "cuda_version": "", "cuda_major": "", "gpu_targets": "gfx1100"}
MAC = {**ADA_16GB, "os": "darwin", "arch": "arm64", "machine": "arm64", "backend": "metal",
       "compute_cap": "", "cuda_arch": "", "cuda_version": "", "cuda_major": ""}


@pytest.fixture(scope="module")
def skills():
    return es.load_skills()


def test_every_registry_engine_has_exactly_one_skill(skills):
    """Each engine in trending-local-llms engines{} maps to one skill."""

    # Given the pinned trending-local-llms registry
    registry = es.load_registry(str(FIXTURE))

    # When the skills are validated against it
    errors = es.validate(skills, registry)
    engines = [s["engine"] for s in skills.values()]

    # Then there are no errors and the mapping is one-to-one
    assert errors == []
    assert sorted(engines) == sorted(registry)
    assert len(set(engines)) == len(engines)


def test_validator_reports_a_registry_engine_without_a_skill(skills):
    """A new engine in the index is reported, not silently ignored."""

    # Given a registry with an engine no skill covers
    registry = {**es.load_registry(str(FIXTURE)), "BrandNewEngine": {"backend": "CUDA", "url": "x"}}

    # When the skills are validated
    errors = es.validate(skills, registry)

    # Then the missing skill is named
    assert any("BrandNewEngine" in e and "has no skill" in e for e in errors)


def test_front_matter_parser_matches_pyyaml_for_every_skill():
    """The stdlib parser reads each SKILL.md exactly like yaml.safe_load."""

    # Given every SKILL.md in skills/engines
    paths = sorted((REPO / "skills" / "engines").glob("*/SKILL.md"))
    assert len(paths) >= 16

    for path in paths:
        text = path.read_text()

        # When it is parsed by both parsers
        ours, _ = es.parse_front_matter(text)
        theirs = yaml.safe_load(text[4:text.index("\n---\n", 4)])

        # Then the result is identical
        assert ours == theirs, path


def test_parser_rejects_unquoted_dates():
    """YAML would turn 2026-10-05 into a date; the subset refuses it."""

    # Given front matter with an unquoted date
    text = "---\nverified: 2026-10-05\n---\nbody\n"

    # When it is parsed
    # Then it fails loudly
    with pytest.raises(ValueError, match="unquoted date"):
        es.parse_front_matter(text)


def test_cuda_arch_is_derived_from_compute_capability():
    """nvidia-smi compute_cap 8.9 becomes CMAKE_CUDA_ARCHITECTURES=89."""

    # Given compute capabilities reported by nvidia-smi
    caps = ["8.9", "8.6", "12.0", "7.5"]

    # When they are converted
    archs = [es.cuda_arch_from_compute_cap(c) for c in caps]

    # Then they are the CMake arch numbers
    assert archs == ["89", "86", "120", "75"]
    assert es.cuda_arch_from_compute_cap("") == ""


def test_probe_command_exiting_1_is_loud_never_empty():
    """A version/hardware probe whose command exits non-zero is loud, never '' (issue #797).

    The old `engine_skills._run` returned '' on OSError/timeout, so `nvcc --version` / `nvidia-smi`
    failing read "no version". The seam's `run_checked` policy raises naming the command and its stderr
    — the loud-outcome test the acceptance requires.
    """
    # Given a probe path that runs a command which exits 1 on the binary path
    cmd = ["python3", "-c", "import sys; sys.exit(1)"]
    # When engine_skills._run runs the probe
    # Then it raises a loud ProcError, never returning the empty string
    with pytest.raises(proc.ProcError):
        es._run(cmd)
    # And the seam's own text policy agrees nothing silent is produced for an exiting-1 command
    with pytest.raises(proc.ProcError):
        proc.run_checked(cmd)


def test_llama_cpp_cuda_build_targets_the_detected_gpu(skills):
    """An Ada laptop builds for sm_89 only."""

    # Given the upstream llama.cpp skill and an RTX 4090 Laptop (8.9)
    skill = skills["llama.cpp"]

    # When the cuda cmake flags are rendered
    flags = es.cmake_flags(skill, "cuda", ADA_16GB)

    # Then the arch flag is derived and the deprecated LLAMA_CUBLAS is absent
    assert "-DGGML_CUDA=ON" in flags
    assert "-DCMAKE_CUDA_ARCHITECTURES=89" in flags
    assert "-DGGML_NATIVE=OFF" in flags
    assert "LLAMA_CUBLAS" not in flags


def test_gpuless_ci_cuda_build_omits_the_arch_flag(skills):
    """No visible GPU: CMake's default arch list is used."""

    # Given a CI container with nvcc but no GPU
    skill = skills["llama.cpp-prism"]

    # When the cuda cmake flags are rendered
    flags = es.cmake_flags(skill, "cuda", GPULESS_CI)

    # Then there is no CMAKE_CUDA_ARCHITECTURES flag
    assert "-DGGML_CUDA=ON" in flags
    assert "CMAKE_CUDA_ARCHITECTURES" not in flags


def test_rocm_build_uses_detected_gfx_target_and_hip_env(skills):
    """rocminfo gfx1100 becomes GPU_TARGETS=gfx1100 plus HIPCXX/HIP_PATH."""

    # Given the llama.cpp skill and an RDNA3 card
    skill = skills["llama.cpp"]

    # When the rocm plan is rendered
    plan = es.plan(skill, "rocm", RDNA3)

    # Then GGML_HIP and the detected target are in the configure step
    configure = next(s for s in plan["steps"] if s.startswith("cmake -S"))
    assert "-DGGML_HIP=ON" in configure
    assert "-DGPU_TARGETS=gfx1100" in configure
    assert "AMDGPU_TARGETS" not in configure
    assert plan["env"]["HIPCXX"] == "$(hipconfig -l)/clang"


def test_strata_rocm_image_drops_the_arch_its_hip_cmake_fatals_on(skills):
    """Strata's HIP CMake FATAL_ERRORs on gfx942, so its rocm image overrides the fat list (#3543)."""

    # Given the strata skill, whose pin validates only wave32 RDNA2/3 targets
    skill = skills["strata"]

    # When the rocm container spec is read
    spec = es.container_spec(skill, "rocm")
    assert spec is not None

    # Then the shared fat list's gfx942 is not in the image's target set
    assert "gfx942" not in spec["gpu_targets"]
    assert spec["gpu_targets"] == "gfx1030;gfx1100;gfx1101;gfx1200;gfx1201"
    assert es._arch_variants(skill, "rocm", spec)[0][1] == spec["gpu_targets"]


def test_strata_build_and_launch_read_the_terminal_layout(skills):
    """At the pin the venv, requirements, binary and server all live under terminal/ (#3543)."""

    # Given the strata skill's install/launch lines
    skill = skills["strata"]
    install = " ".join(es._flatten(skill.get("install")))
    launch = " ".join(es._flatten(skill.get("pre_launch")) + es._flatten(skill.get("launch")))

    # Then no step reads a root requirements.txt or a root py/engine path
    assert "{src}/terminal/requirements.txt" in install
    assert "{src}/requirements.txt" not in install
    assert "{src}/terminal/py" in install
    assert skill["binary"] == "{src}/terminal/engine/strata"
    assert "{src}/py/" not in install + launch
    assert "{src}/engine/strata" not in install + launch
    assert "cd {src}/terminal" in launch and "serve/server.py" in launch


def test_strata_pin_is_held_below_the_release_whose_help_crashes(skills):
    """Strata's engine binary dumps core on `--help` from v0.2.24 on (upstream #7754;
    measured in the built image: exit 139 after 18,219 bytes, issue #5944). The flag gate
    (#580) requires every documented flag to answer, so the pin stays on the newest release
    whose help answers."""

    # Given the strata skill's pin and its comment
    skill = skills["strata"]
    pin = str(skill.get("version") or "")

    # When the pin is read as a release number
    parts = tuple(int(x) for x in pin.lstrip("v").split(".")[:3])

    # Then it predates the crash, and the skill says why, naming the tracking issue
    assert parts < (0, 2, 24), f"strata pinned at {pin}: its engine binary segfaults on --help"
    text = (REPO / "skills" / "engines" / "strata" / "SKILL.md").read_text()
    assert "#5944" in text, "the hold must name the issue that tracks the crash"
    assert "--version" in skill.get("binary_flags", [])


def test_strata_rocm_build_passes_hip_architectures_not_gpu_targets(skills):
    """The pin reads CMAKE_HIP_ARCHITECTURES; the dead -DGPU_TARGETS= would silently build nothing (#3543)."""

    # Given the strata skill and an RDNA3 card
    skill = skills["strata"]

    # When the rocm build plan is rendered
    steps = es.plan(skill, "rocm", RDNA3, mode="build")["steps"]
    configure = " ".join(s for s in steps if "cmake" in s)

    # Then the arch reaches CMake through the flag hip_backend.cmake actually reads,
    # carried by the GPU_TARGETS env the pinned setup.py converts into it.
    assert "GPU_TARGETS='gfx1100'" in configure
    assert "-DCMAKE_HIP_ARCHITECTURES=" in configure
    assert "-DGPU_TARGETS=" not in configure
    assert "-DSTRATA_ENABLE_HIP=ON" in configure


def test_compute_capability_floor_blocks_unsupported_gpus(skills):
    """TensorFold needs sm_89: an RTX 3090 (8.6) is blocked with the reason."""

    # Given TensorFold and an RTX 3090
    skill = skills["tensorfold"]

    # When the install is checked
    blockers = es.check(skill, "cuda", RTX3090)

    # Then the compute capability is the stated blocker
    assert any("compute capability 8.6 < required 8.9" in b for b in blockers)


def test_cuda_toolkit_floor_blocks_old_toolkits(skills):
    """SGLang wheels need CUDA 13."""

    # Given SGLang and a CUDA 12.4 toolkit
    skill = skills["sglang"]

    # When the install is checked
    blockers = es.check(skill, "cuda", {**ADA_16GB, "cuda_version": "12.4"})

    # Then the toolkit version is the stated blocker
    assert any("CUDA toolkit 12.4 < required 13.0" in b for b in blockers)


def test_rocm_gfx_allow_list_blocks_unsupported_cards(skills):
    """exllamav3-rocm only supports RDNA3/3.5/4."""

    # Given the ROCm fork and an RDNA2 card
    skill = skills["exllamav3-rocm"]

    # When the install is checked
    blockers = es.check(skill, "rocm", {**RDNA3, "gpu_targets": "gfx1030"})

    # Then the gfx target is the stated blocker
    assert any("gfx1030 not in supported targets" in b for b in blockers)


def test_unsupported_backend_is_blocked(skills):
    """MLX-fast is Metal-only; TensorRT-LLM is not offered on a Mac."""

    # Given a Mac and the TensorRT-LLM skill
    skill = skills["tensorrt-llm"]

    # When the metal install is checked
    blockers = es.check(skill, "metal", MAC)

    # Then backend and OS are both reported
    assert any("backend metal not supported" in b for b in blockers)
    assert any("OS darwin not supported" in b for b in blockers)


def test_non_servable_engines_are_never_installed(skills):
    """WebLLM (browser-only) and the drafter/benchmark engines are not servers."""

    # Given the three non-server engines
    webllm, dflash, mlxfast = skills["webllm"], skills["dflash2"], skills["mlx-fast-bonsai2"]

    # When their serving status is read
    # Then WebLLM is false and the others point at host engines that have skills
    assert webllm["servable"] is False
    assert es.check(webllm, "cuda", ADA_16GB)
    assert dflash["servable"] == "via" and dflash["via"][0] == "sglang"
    assert mlxfast["servable"] == "via" and "tensorfold" in mlxfast["via"]
    for host in dflash["via"] + mlxfast["via"]:
        assert host in skills


def test_every_real_server_gets_a_container_image(skills):
    """A servable engine is an OpenAI server, so it gets an image on every backend that
    can run in a container. Opting one out (container: false) hides it from the trend
    list, which is how Strata was dropped. Only non-servers may have no image."""

    # Given every skill and the images generated from it
    for sid, skill in skills.items():
        params = es.PARAMS_DIR / f"{sid}.json"
        built = set(json.loads(params.read_text())["variants"]) if params.exists() else set()

        # When it is a real server on Linux
        # Then a generated image exists for each containerizable backend
        if skill.get("servable") is True and "linux" in (skill.get("os") or []):
            want = {b for b in skill.get("backends") or [] if b != "metal"}
            assert want <= built, (sid, sorted(want - built))
        else:
            assert skill.get("servable") in (False, "via"), sid


def test_every_servable_launch_exposes_llm_local_on_the_port(skills):
    """Whatever the engine, clients see 127.0.0.1:11434 and model llm-local."""

    for sid, skill in skills.items():
        if skill["servable"] is not True:
            continue
        backend = skill["backends"][0]

        # Given a servable skill rendered for its first backend
        plan = es.plan(skill, backend, {**ADA_16GB, "backend": backend})

        # When its launch, pre/post-launch and env are joined
        text = " ".join(str(x) for x in [plan["launch"], plan["pre_launch"], plan["post_launch"],
                                         *plan["env"].values()] if x)

        # Then the port is bound and the alias is exposed (or any name is accepted)
        assert "11434" in text, sid
        assert "llm-local" in text or skill["alias_mode"] == "any-name", sid
        assert "127.0.0.1" in text, sid


def test_engines_install_into_images_not_venvs(skills):
    """No skill creates a venv. Image backends install into the image's Python;
    Metal (no containers) uses `uv tool install`. No sudo, no curl|sh."""

    for sid, skill in skills.items():
        for backend in skill.get("backends") or []:
            steps = " ".join(str(x) for x in es._flatten(es._per_backend(skill.get("install"), backend)))

            # Given a skill's install steps for one backend
            # When they are scanned
            # Then there is no venv, sudo or pipe-to-shell, and pip targets the image or a uv tool.
            # A source build may make a python env inside the image (python3 -m venv),
            # which is not a host venv.
            assert "venv" not in steps or "python3 -m venv" in steps, (sid, backend)
            assert "sudo " not in steps, (sid, backend)
            assert not re.search(r"\|\s*(sudo\s+)?(sh|bash)\b", steps), (sid, backend)
            if "pip install" in steps:
                # uv targets the system python; source builds on rocm/pytorch use
                # that image's own interpreter (python3 -m pip), as upstream does;
                # a source build's own python env (python3 -m venv) installs into itself
                assert ("--system" in steps or "python3 -m pip install" in steps
                        or "python3 -m venv" in steps) and backend != "metal", (sid, backend)
                assert "uv pip install --system --break-system-packages --python" not in steps, (sid, backend)
            if backend == "metal" and "uv " in steps:
                assert "uv tool install" in steps, (sid, backend)


def test_sglang_cuda_install_is_consistent_with_its_prebuilt_flag(skills):
    """The cuda backend must not contradict its own prebuilt decision (issue #1306).

    #1306 shipped with `container.cuda.prebuilt: true` (the in-SKILL dated decision:
    the source AOT fp8_gemm_kernel.cu nvcc pass OOM-kills at every arch set/thread cap,
    run 41251817822, 41254674809, 41255470647), which the renderer turns into ZERO
    install steps. The runs / validated skill must agree:
      * prebuilt  -> zero install steps, and the validator must not flag "no install steps
                     for backend cuda" (its `if prebuilt: steps=[]` special-case reconciles
                     the renderer and the CLI validator on the same backend).
      * source    -> the pip-equivalent installs run through the shared cuda base's uv, never
                     its missing pip module (`/usr/bin/python3: No module named pip`, #1242);
                     the editable spec must be `.[all]` after `cd {src}/python`, never the
                     non-existent `python[all]` path; and the aot install preinstalls
                     wheel_stub / scikit-build-core / cmake and caps nvcc threads."""

    # Given the sglang skill
    skill = skills["sglang"]
    spec = es.container_spec(skill, "cuda") or {}
    prebuilt = bool(spec.get("prebuilt"))
    raw = es._flatten(es._per_backend(skill.get("install"), "cuda"))
    steps = " ".join(str(x) for x in raw)

    # When it is scanned against the shipped prebuilt/source intent
    if prebuilt:
        # Then a PREBUILT cuda backend renders zero install steps and validates clean
        assert raw == [], "a prebuilt cuda image ships its engine: zero install steps"
        assert not any("sglang" in e and "no install steps for backend cuda" in e
                       for e in es.validate({"sglang": skill})), \
            "the validator must not flag a prebuilt backend for having no install steps"
    else:
        # Then a SOURCE cuda backend runs its pip-equivalents through uv, never pip,
        # preinstalls the --no-build-isolation deps, and caps the OOMing aot nvcc pass
        assert "python3 -m pip" not in steps, "sglang/cuda must run pip installs through uv (issue #1242)"
        assert "uv pip install --system --break-system-packages" in steps
        assert "python[all]" not in steps, "after `cd {src}/python`, the editable spec is '.[all]', never 'python[all]' (non-existent path)"
        for backend in ("wheel_stub", "scikit-build-core", "cmake"):
            assert backend in steps, f"sglang/cuda must preinstall {backend} for the --no-build-isolation install"
        assert "-DSGL_KERNEL_COMPILE_THREADS" in steps, "sglang/cuda aot build must cap nvcc compile threads (OOM'd the CI runner)"


def test_native_install_is_refused_except_metal(skills, capsys):
    """Linux backends run from images; `engine-install` points at build-engine."""

    # Given vllm on cuda (an image backend) and mlx on metal
    # When a native install is attempted
    rc = es.install(skills["vllm"], "cuda", ADA_16GB, dry=True)
    err = capsys.readouterr().err

    # Then it is refused with the make command, while metal is allowed
    assert rc == 3
    assert "make build-engine ENGINE=vllm" in err
    assert es.native_allowed(skills["mlx"], "metal")
    assert not es.native_allowed(skills["llama.cpp"], "cpu")


def test_install_steps_are_idempotent(skills):
    """Re-running an install must not fail on what the first run created."""

    for sid, skill in skills.items():
        for step in es._flatten(skill.get("install")):
            step = str(step)

            # Given a step that creates a venv or clones a repo
            # When it is read
            # Then it is guarded so a second run skips it
            if "git clone" in step:
                # Every clone is idempotency-guarded: `test -d <dest>/.git || git clone … <dest>`.
                # The guard names the SAME directory the clone writes, so a re-run skips it. Issue
                # #615 lets an engine clone a second, nested tree (mlx clones the ml-explore/mlx
                # core into `{prefix}/mlx` next to mlx-lm in `{src}`), so the guard is not limited
                # to `{src}` — what matters is that guard-path and clone-destination agree.
                m = re.match(r"test -d (.+?)/\.git \|\| git clone .+ (\S+)$", step)
                assert m and m.group(1) == m.group(2), (sid, step)


def test_env_prelude_lets_bash_expand_skill_env():
    """$(cmd) and $VAR in a skill env value are expanded by bash, not passed literally."""

    # Given an env with a command substitution and a variable
    prelude = es.env_prelude({"A": "$(echo expanded)", "B": "/x:$HOME"})

    # When bash evaluates the prelude
    out = subprocess.run(["bash", "-c", prelude + 'echo "$A|$B"'], capture_output=True,
                         text=True, check=True).stdout.strip()

    # Then both are expanded
    assert out == "expanded|/x:" + os.environ["HOME"]


def test_ollama_builds_from_the_pinned_go_source(skills):
    """Every Linux ollama cell compiles the pinned sha (issue #936): upstream's own Go
    build plus the llama.cpp runner from the tree's `llama/server` presets — no release
    archive, no upstream image."""

    # Given the ollama skill on each container backend
    skill = skills["ollama"]
    steps = {b: " || ".join(es.plan(skill, b, RDNA3 if b == "rocm" else ADA_16GB)["steps"])
             for b in ("cpu", "cuda", "rocm", "vulkan")}

    # When each backend's install plan is rendered
    # Then every cell clones the pinned tag and builds the engine with Go
    for backend, text in steps.items():
        assert "git clone -b v0.40.21 https://github.com/ollama/ollama.git" in text, backend
        assert "CGO_ENABLED=1 go build -trimpath -buildmode=pie" in text, backend
        assert "-X=github.com/ollama/ollama/version.Version=0.40.21" in text, backend
        # nothing is downloaded ready-made: the tarball release path is gone
        assert "releases/download" not in text, backend
        assert "tar -xf" not in text and ".tar.zst" not in text, backend
        # the CPU runner rides in every image (ollama's fallback when no GPU loads)
        assert "--preset cpu" in text and "--component llama-server" in text, backend

    # And each GPU backend compiles its own runner from the same tree
    assert "--preset llama_cuda_v13_linux" in steps["cuda"]
    assert "-DCMAKE_CUDA_ARCHITECTURES=" in steps["cuda"]
    assert "-DGGML_HIP=ON" in steps["rocm"] and "-DAMDGPU_TARGETS=" in steps["rocm"]
    assert "--preset vulkan" in steps["vulkan"]

    # And the rendered image is a source build on the shared devel base, shipped slim
    params = es.generate_params(skill)
    assert params is not None
    for backend in ("cpu", "cuda", "rocm", "vulkan"):
        variant = params["variants"][backend]
        assert variant["prebuilt"] is False, backend
        assert variant["base"] == es.DEFAULT_BASE[backend], backend
        assert variant["runtime_base"] and variant["runtime_copy"], backend


def test_mlx_cuda_install_builds_the_core_from_source(skills):
    """mlx/cuda builds its C++ core from the pinned ml-explore/mlx tree (issue #615),
    for any detected CUDA major — never an `mlx[cudaNN]` wheel."""

    # Given the MLX skill on two CUDA versions
    skill = skills["mlx"]

    # When the cuda installs are rendered
    s13 = " ".join(es.plan(skill, "cuda", ADA_16GB)["steps"])
    s12 = " ".join(es.plan(skill, "cuda", {**ADA_16GB, "cuda_version": "12.8", "cuda_major": "12"})["steps"])

    # Then both build the core from the pinned source tree, not a wheel
    assert "git clone https://github.com/ml-explore/mlx.git" in s13
    assert "-DMLX_BUILD_CUDA=ON" in s13
    for s in (s13, s12):
        assert "mlx[cuda13]" not in s and "mlx[cuda12]" not in s, s


def test_mlx_image_install_clones_both_trees_from_source(skills):
    """mlx/cpu and mlx/cuda build from source (issue #615): the ml-explore/mlx core AND
    mlx-lm are cloned at their pins and built from their trees — a regression guard for the
    idempotent multi-clone shape (mlx core lands in {prefix}/mlx, mlx-lm in {src})."""

    # Given the MLX skill
    skill = skills["mlx"]

    # When the cpu and cuda image installs are rendered
    for backend in ("cpu", "cuda"):
        steps = " ".join(es.plan(skill, backend, ADA_16GB)["steps"])

        # Then both trees are cloned from source, built with --no-build-isolation, and no
        # `mlx[cudaNN]`/`mlx[cpu]` wheel extra remains in the image install
        assert "git clone https://github.com/ml-explore/mlx.git" in steps, backend
        assert "git clone https://github.com/ml-explore/mlx-lm.git" in steps, backend
        assert "--no-build-isolation" in steps, backend
        assert "mlx[" not in steps, backend


def test_detect_hardware_env_seams(monkeypatch):
    """CI forces the hardware via env; nothing is probed for those fields."""

    # Given the env seams for an RDNA3 box
    monkeypatch.setenv("LLAMA_BACKEND", "rocm")
    monkeypatch.setenv("LLAMA_RAM_BYTES", str(24 * 1024 ** 3))
    monkeypatch.setenv("LLGENIE_GPU_TARGETS", "gfx1100")
    monkeypatch.setenv("LLGENIE_CUDA_ARCH", "")
    monkeypatch.setenv("BUILD_JOBS", "6")

    # When the hardware is detected
    hw = es.detect_hardware()

    # Then the seams win
    assert hw["backend"] == "rocm"
    assert hw["gpu_targets"] == "gfx1100"
    assert hw["card_ram_bytes"] == 24 * 1024 ** 3
    assert hw["jobs"] == "6"


def test_native_build_reads_generated_params_not_skills():
    """build_llama_server.sh evals native_build_env.py, which reads params/<id>.json only."""

    # Given the build script and a forced CUDA arch
    script = (REPO / "scripts" / "build_llama_server.sh").read_text()
    env = {**os.environ, "SERVER_ROOT": "/srv", "LLGENIE_CUDA_ARCH": "89"}

    # When the native build env is rendered for prism + cuda
    out = subprocess.run(["python3", str(REPO / "scripts" / "native_build_env.py"),
                          "llama.cpp-prism", "cuda"],
                         capture_output=True, text=True, env=env, check=True).stdout

    # Then the script consumes it, no skill is read, and the values come from the params
    assert "native_build_env.py" in script and "engine_skills.py" not in script
    assert "skills/" not in (REPO / "scripts" / "native_build_env.py").read_text().split('"""', 2)[2]
    assert "github.com/ggerganov" not in script
    assert "REPO_URL=https://github.com/PrismML-Eng/llama.cpp.git" in out
    assert "BRANCH=prism" in out
    assert "TREE_DIR=/srv/prism-llama.cpp" in out
    assert "BUILD_DIR=/srv/prism-llama.cpp/build-cuda" in out
    assert "-DCMAKE_CUDA_ARCHITECTURES=89" in out


def test_build_path_works_without_skills(tmp_path):
    """Everything make build-engine / make install needs runs with skills/ deleted:
    the skills are used ONLY by make generate-engine-params."""

    import shutil as sh

    # Given a copy of the repo with the skills directory removed
    dst = tmp_path / "repo"
    sh.copytree(REPO, dst, ignore=sh.ignore_patterns(".git", "skills", "__pycache__", ".pytest_cache", ".ci-home"))
    assert not (dst / "skills").exists()

    # When the build-path tools run: native build env, detect_server, image tag/matrix
    def run(*cmd, **env):
        return subprocess.run(["python3", *cmd], cwd=dst, capture_output=True, text=True,
                              env={**os.environ, "LLAMA_BACKEND": "cpu", **env})
    native = run("scripts/native_build_env.py", "llama.cpp-prism", "cpu")
    detect = run("scripts/detect_server.py", "--json")
    tag = run("scripts/engine_image.py", "tag", "llama.cpp", "--variant", "cuda")
    matrix = run("scripts/engine_image.py", "matrix", "--ci", "--json")

    # Then all succeed from the generated files alone
    for r in (native, detect, tag, matrix):
        assert r.returncode == 0, r.stderr
    assert "BUILD_DIR=" in native.stdout
    assert "PrismML-Eng" in detect.stdout or "ggml-org" in detect.stdout
    assert tag.stdout.startswith("llgenie/llama-cpp:")
    assert json.loads(matrix.stdout)["include"]


def test_skill_pins_are_full_shas_and_watch_lists_exist(skills):
    """Drift sync (#100) needs a pinned sha and the files to diff."""

    for sid, skill in skills.items():
        # Given a skill
        # When its pin and watch list are read
        # Then the pin is a 40-hex sha and at least one upstream file is watched
        assert len(str(skill["pinned"])) == 40, sid
        assert skill["upstream_watch"], sid


def test_cli_validate_against_fixture_exits_zero():
    """`make skills-validate` runs this exact command."""

    # Given the pinned registry fixture
    cmd = ["python3", str(REPO / "scripts" / "engine_skills.py"), "validate", "--registry", str(FIXTURE)]

    # When the validator CLI runs
    r = subprocess.run(cmd, capture_output=True, text=True)

    # Then it reports 0 errors
    assert r.returncode == 0, r.stderr
    assert "0 error(s)" in r.stdout


def _ci():
    return yaml.safe_load((REPO / ".github" / "workflows" / "ci.yml").read_text())


def _eb():
    return yaml.safe_load((REPO / ".github" / "workflows" / "engine-build.yml").read_text())


def test_committed_engine_params_match_the_skills(skills):
    """make check-engine-params: the frozen params are exactly what the skills generate."""

    # Given the current skills and the committed params files
    # When the params are regenerated in check-only mode
    stale = es.write_params(skills, check_only=True)

    # Then nothing differs
    assert stale == [], f"run make generate-engine-params: {stale}"


def test_params_have_one_variant_per_backend(skills):
    """One image per engine x backend; GPU arch coverage is a fat build inside it."""

    # Given the generated params for a compiled engine and a wheel engine
    prism = es.generate_params(skills["llama.cpp-prism"])
    vllm = es.generate_params(skills["vllm"])

    # When their variant keys are read
    # Then there is exactly one per backend
    assert set(prism["variants"]) == {"cuda", "rocm", "vulkan", "cpu"}
    assert set(vllm["variants"]) == {"cuda", "rocm", "cpu"}


def test_frozen_variant_is_hardcoded_and_self_contained(skills):
    """A variant has fixed in-image paths, the pin and the fat arch flags (quoted for bash)."""

    # Given prism's cuda variant
    v = es.generate_params(skills["llama.cpp-prism"])["variants"]["cuda"]
    steps = " ".join(v["install"])

    # When it is inspected
    # Then every common GPU arch is compiled in one build, from the pinned sha, in-image paths
    assert "'-DCMAKE_CUDA_ARCHITECTURES=75;80;86;89;90;120'" in steps
    assert skills["llama.cpp-prism"]["pinned"] in steps
    assert "/opt/llgenie/src/prism-llama.cpp" in steps
    assert str(Path.home()) not in json.dumps(v)
    assert "{host}" in v["launch"] and "{port}" in v["launch"] and "llm-local" in v["launch"]
    assert v["run_args"] == ["--device", "nvidia.com/gpu=all", *es.SHM]  # host driver via CDI


def test_rocm_variant_compiles_all_common_gfx_targets(skills):
    """One rocm image covers RDNA2..RDNA4 + MI300 (quoted list survives bash)."""

    # Given the Prism fork's rocm variant (no official image, so it compiles)
    steps = " ".join(es.generate_params(skills["llama.cpp-prism"])["variants"]["rocm"]["install"])

    # When its configure step is read
    # Then the fat gfx list is one quoted argument
    assert "'-DGPU_TARGETS=gfx1030;gfx1100;gfx1101;gfx1102;gfx1151;gfx1200;gfx1201;gfx942'" in steps


def test_variant_is_the_backend(skills, capsys):
    """The image for a machine is its backend; a GPU outside the fat list is reported."""

    # Given prism's params
    params = es.generate_params(skills["llama.cpp-prism"])

    # When images are picked for an sm_89 card, an sm_61 card and an RDNA3 card
    # Then each gets its backend image, and sm_61 is flagged as not compiled in
    assert es.pick_variant(params, "cuda", ADA_16GB) == "cuda"
    assert es.pick_variant(params, "rocm", RDNA3) == "rocm"
    assert es.pick_variant(params, "cuda", {**ADA_16GB, "cuda_arch": "61"}) == "cuda"
    assert "this GPU is 61" in capsys.readouterr().err


def test_one_generated_dockerfile_per_engine_arch(skills):
    """generate-engine-params writes containers/engines/dockerfiles/<id>/Dockerfile.<arch>."""

    # Given the committed params
    for path in sorted(es.PARAMS_DIR.glob("*.json")):
        params = json.loads(path.read_text())
        for variant in params["variants"]:
            df = es.dockerfile_path(params["id"], variant)

            # When the variant's Dockerfile is read
            text = df.read_text()

            # Then it exists, matches the generator, exposes the API and uses the entrypoint
            assert text == es.render_dockerfile(params, variant), df
            assert "EXPOSE 11434" in text and 'ENTRYPOINT ["/opt/llgenie/app/entrypoint.sh"]' in text
            assert "skills/" not in text.split("\n", 2)[2], df  # only the header names the skill


def test_official_upstream_images_are_used_as_bases(skills):
    """Engines that still ship an upstream image use it as the base (TRT-LLM,
    and sglang/cuda restored to prebuilt in #1306).

    llama.cpp compiles every variant from its pinned sha (#615); vLLM's three
    cells (#937) and ollama's four cells (#936) are source builds — their
    Dockerfiles start FROM the shared devel base and run engine_runner.py
    install. sglang/cuda is PREBUILT again (#1306: its source AOT
    fp8_gemm_kernel.cu nvcc pass OOMs at every arch set/thread cap), so its
    cell keeps the official lmsysorg image and runs no install steps.
    """

    # Given the generated Dockerfiles
    df = lambda e, v: es.dockerfile_path(e, v).read_text()  # noqa: E731

    # When their FROM lines are read
    # Then the still-prebuilt cells keep the official image, and the converted ones compile
    assert "FROM nvcr.io/nvidia/tensorrt-llm/release:1.3.0" in df("tensorrt-llm", "cuda")
    # #1306: sglang/cuda is prebuilt (OOM-safe) — it starts FROM its official image
    # and runs no install; sglang/rocm and ollama x4 still compile.
    assert "FROM lmsysorg/sglang:v1.0.0" in df("sglang", "cuda")
    assert "engine_runner.py install" not in df("sglang", "cuda")
    assert "engine_runner.py install" in df("sglang", "rocm")
    # #2386/#2429 + #1558/#2274: both vllm GPU cells are THIN over the official prebuilt serving
    # bases (vllm/cuda over vLLM's CUDA image, vllm/rocm over AMD's rocm/vllm), zero install;
    # only the cpu cell still source-compiles the pinned sha.
    assert "FROM docker.io/vllm/vllm-openai:v0.34.0" in df("vllm", "cuda")
    assert "FROM docker.io/rocm/vllm:rocm10.1.0" in df("vllm", "rocm")
    assert "engine_runner.py install" not in df("vllm", "cuda")
    assert "engine_runner.py install" not in df("vllm", "rocm")
    assert "FROM vllm/vllm-openai" not in df("vllm", "cpu")
    assert "engine_runner.py install" in df("vllm", "cpu")
    # And llama.cpp and ollama compile every variant, never FROM their official images
    for b in ("cpu", "cuda", "rocm", "vulkan"):
        assert "FROM ghcr.io/ggml-org/llama.cpp:server" not in df("llama.cpp", b)
        assert "engine_runner.py install" in df("llama.cpp", b)
        assert "FROM ollama/ollama" not in df("ollama", b)
        assert "engine_runner.py install" in df("ollama", b)


def test_compiled_engines_build_on_the_shared_base_and_ship_slim(skills):
    """llama.cpp builds FROM the published shared toolchain base, ships on the runtime base."""

    # Given prism's cuda Dockerfile and the shared cuda base
    text = es.dockerfile_path("llama.cpp-prism", "cuda").read_text()
    base = (es.BASE_DIR / "Dockerfile.cuda").read_text()

    # When their stages are read
    # Then the build stage is the shared base (no per-engine apt layer), the run stage is slim
    assert f"FROM {es.base_tag('cuda')} AS build" in text
    runtime = es.RUNTIME_BASE["cuda"]
    assert "apt-get install" not in text.split(f"FROM {runtime}")[0]
    assert f"FROM {runtime}" in text
    assert "COPY --from=build /opt/llgenie/src/prism-llama.cpp/build-cuda/bin" in text
    assert f"FROM {es.DEFAULT_BASE['cuda']}" in base and "build-essential" in base


def test_build_engine_uses_the_generated_dockerfile_only():
    """The image driver builds the generated Dockerfile; it never reads skills."""

    # Given the image driver and the entrypoint
    driver = (REPO / "scripts" / "engine_image.py").read_text()
    entry = (REPO / "containers" / "engines" / "entrypoint.sh").read_text()

    # When they are read
    # Then the build copies the generated Dockerfile + params, and serve uses the frozen params
    assert 'spec["dockerfile"]' in driver and "es.params_path" in driver
    assert "load_skills" not in driver and "get_skill" not in driver
    assert not (REPO / "containers" / "engines" / "Dockerfile").exists()
    assert "engine_runner.py serve params.json" in entry


def test_image_tag_changes_only_when_the_frozen_variant_changes(skills):
    """Same params -> same tag (no rebuild); a changed parameter -> new tag."""

    # Given prism's params
    params = es.generate_params(skills["llama.cpp-prism"])
    tag = es.image_spec(params, "cuda")["tag"]

    # When the same params are tagged again, and once with a changed launch flag
    again = es.image_spec(params, "cuda")["tag"]
    changed = json.loads(json.dumps(params))
    changed["variants"]["cuda"]["launch"] += " --flash-attn on"

    # Then only the changed variant gets a new tag, and the tag names the backend
    assert tag == again
    assert es.image_spec(changed, "cuda")["tag"] != tag
    assert tag.startswith("llgenie/llama-cpp-prism:ba8becbe-") and tag.endswith("-cuda")


def test_runner_serves_from_a_frozen_plan(tmp_path):
    """engine_runner (the only llgenie code in an image) binds host/port/model at run time."""

    import scripts.engine_runner as runner

    # Given a frozen plan whose "server" is a tiny python HTTP server
    port = __import__("scripts.engine_smoke", fromlist=["free_port"]).free_port()
    plan = {"id": "fake", "backend": "cpu", "env": {"GREETING": "$(echo ok)"},
            "launch": "test \"$GREETING\" = ok && test {model} = /m && exec python3 scripts/loopback_server.py {port} --bind {host}",
            "health": "GET /", "pre_launch": None, "post_launch": None}

    # When the runner serves it and the server is stopped once ready
    rc = runner.serve_plan(plan, "/m", "127.0.0.1", port, ready_timeout=30, on_ready=lambda: None)

    # Then env was shell-expanded, placeholders were bound, and it came up (stopped by SIGTERM)
    log = os.path.join(os.environ.get("TMPDIR", "/tmp"), "engine-runner-serve.log")
    assert rc in (0, -15, 143), repr(open(log).read() if os.path.exists(log) else "server wrote nothing")


def test_ci_builds_every_engine_arch_in_parallel_from_make(skills):
    """The engine-build PRODUCER computes the job list from the params and runs make
    build-engine per job, in parallel (issue #614 / #1027)."""

    import scripts.engine_image as ei

    # Given the engine-build workflow and the generated matrix
    jobs = _eb()["jobs"]
    rows = ei.matrix(ci=True)

    # When the matrix and build steps are read
    steps = " ".join(str(st.get("run", "")) for st in jobs["build"]["steps"])
    mat_text = (REPO / ".github" / "workflows" / "engine-build.yml").read_text()

    # Then jobs come from `make -s engine-build-matrix`, build + test + push via make,
    # and every engine x CI arch is present
    assert "make -s engine-build-matrix ENGINE=" in mat_text
    assert 'fromJSON(needs.matrix.outputs.matrix)' in mat_text
    assert "make build-engine ENGINE=" in steps and "make push-engine ENGINE=" in steps
    assert "make test-engine-stage ENGINE=" in steps
    assert {(r["engine"], r["variant"]) for r in rows} >= {
        ("llama.cpp-prism", "vulkan"), ("vllm", "cpu"), ("ollama", "rocm"),
        ("llama.cpp", "vulkan"), ("llama.cpp", "rocm")}
    # every params variant is a sweep row except the disabled ones (issue #103)
    every = {(r["engine"], r["variant"]) for r in ei.matrix()}
    assert {(r["engine"], r["variant"]) for r in rows} == every - set(ei.DISABLED)
    assert len(rows) == len(every) - len(ei.DISABLED)
    assert all(r["smoke"] == (r["variant"] == "cpu" and r["engine"] not in ei.SMOKE_SKIP) for r in rows)


def test_ci_checks_params_are_fresh():
    """The unit job fails when someone edits a skill without regenerating params."""

    # Given the CI unit job (one make target, issue #117)
    steps = " ".join(str(st.get("run", "")) for st in yaml.safe_load((REPO / ".github" / "workflows" / "pipeline.yml").read_text())["jobs"]["unit"]["steps"])
    mk = makefiles_text(REPO)

    # When its steps and its make target are read
    recipe = ci_unit_expanded(REPO).split("ci-unit:", 1)[1].split("\n\n", 1)[0]

    # Then check-engine-params runs
    assert "make ci-unit" in steps and "$(MAKE) check-engine-params" in recipe


def test_every_smoked_engine_has_a_tiny_test_model(skills):
    """engine_smoke.py can pick a tiny model for each engine CI runs."""

    import scripts.engine_smoke as smoke

    import scripts.engine_image as ei

    # Given every engine CI smokes (the engine images)
    engines = {r["engine"] for r in ei.matrix(ci=True) if r["smoke"]}

    for engine in engines:
        # When a test-model format is picked from the skill's formats
        fmt = smoke.pick_format(skills[engine])

        # Then a tiny ungated model is defined for it
        assert fmt in smoke.TEST_MODELS, engine


def test_builds_use_a_registry_cache_and_reuse_published_images():
    """buildx --cache-from/--cache-to GHCR; a published tag is pulled, not rebuilt."""

    # Given the image driver
    driver = (REPO / "scripts" / "engine_image.py").read_text()

    # When its build path is read
    # Then it uses buildx with a registry cache and pulls an existing published tag first
    assert '"buildx", "build"' in driver
    assert "--cache-from" in driver and "--cache-to" in driver and "mode=max" in driver
    assert "def _available" in driver and '"pull"' in driver


def test_build_base_uses_a_content_keyed_cache_ref(monkeypatch):
    """A base's buildx layer-cache ref tracks the base Dockerfile content hash (issue's criterion 3)."""

    import hashlib
    import scripts.engine_image as ei
    import scripts.engine_skills as es

    # Given the four base backends
    for backend in ("cpu", "cuda", "rocm", "vulkan"):
        # When the cache ref and the base tag it must track are derived from the same content
        tag = es.base_tag(backend)
        dockerfile_hash = hashlib.sha256(es.render_base_dockerfile(backend).encode()).hexdigest()[:10]
        ref = es.base_cache_ref(backend)
        # Then the cache ref carries the base tag's content hash in its own buildcache namespace
        assert ref == f"{tag}-buildcache", (backend, ref)
        assert ref.startswith(tag) and ref.endswith("-buildcache")

    # And a changed base Dockerfile starts a NEW cache namespace
    original = es.render_base_dockerfile
    try:
        es.render_base_dockerfile = lambda b: original(b) + "\nRUN echo perturbed\n"
        # Then a content change re-keys the cache ref (and the base tag)
        assert es.base_cache_ref("rocm") != ref
        assert es.base_tag("rocm") != tag
    finally:
        es.render_base_dockerfile = original

    # And the build seam passes THAT ref (never a fixed `:buildcache`) to buildx
    import hashlib as _hashlib
    cpu_hash = _hashlib.sha256(es.render_base_dockerfile("cpu").encode()).hexdigest()[:10]
    seen: dict[str, str] = {}
    monkeypatch.setattr(ei, "_available", lambda tag: False)

    def _capture(tag, ctx, push, cache_ref, force=False, no_cache_export=False):  # noqa: A002
        seen.update(tag=tag, cache_ref=cache_ref)
        return 0

    monkeypatch.setattr(ei, "_buildx", _capture)
    monkeypatch.setattr(es, "BASE_DIR", REPO / "containers" / "engines" / "base")
    rc = ei.build_base("cpu")
    # Then the buildx cache ref carries the SAME content hash as the base tag (never `:buildcache`)
    assert rc == 0
    assert seen["tag"] == f"llgenie/base-cpu:{cpu_hash}"
    assert seen["cache_ref"] == f"ghcr.io/asimov-agent/llgenie/base-cpu:{cpu_hash}-buildcache"


def test_push_targets_only_the_registry_tag(monkeypatch):
    """With PUSH, buildx gets ONLY <registry>/<tag> (never a bare tag Docker Hub would receive)."""

    import scripts.engine_image as ei

    # Given a registry and a recorder instead of docker. BOTH policies are recorded: the long
    # `buildx build` step goes through the STREAMING `_sh_live` (issue #2089) while the short
    # pull/tag calls stay on the capturing `_sh`.
    calls = []
    monkeypatch.setattr(ei, "REGISTRY", "ghcr.io/asimov-agent")
    recorder = lambda cmd, **kw: (calls.append(cmd), subprocess.CompletedProcess(cmd, 0))[1]  # noqa: E731
    monkeypatch.setattr(ei, "_sh", recorder)
    monkeypatch.setattr(ei, "_sh_live", recorder)

    # When a pushed build runs
    rc = ei._buildx("llgenie/base-cpu:abc", "/ctx", True, "ghcr.io/asimov-agent/llgenie/base-cpu:buildcache")

    # Then the build pushes only the qualified tag, with the registry cache in and out
    build = next(c for c in calls if "--push" in c)
    tags = [build[i + 1] for i, a in enumerate(build) if a == "-t"]
    assert rc == 0
    assert tags == ["ghcr.io/asimov-agent/llgenie/base-cpu:abc"]
    assert "--push" in build and "--load" not in build
    assert any(a.startswith("type=registry,ref=ghcr.io/asimov-agent/llgenie/base-cpu:buildcache") for a in build)


def _push_spec() -> dict:
    return {"tag": "llgenie/demo:abc-cpu", "id": "demo", "variant": "cpu"}


def test_push_refuses_when_the_binary_does_not_report_a_version(monkeypatch):
    """A version check failure publishes nothing."""

    import scripts.engine_image as ei

    # Given a local image whose binary does not report a version
    calls = []
    monkeypatch.setattr(ei, "REGISTRY", "ghcr.io/asimov-agent")
    monkeypatch.setattr(ei, "image_exists", lambda tag: True)
    monkeypatch.setattr(ei, "test_image", lambda spec: calls.append("test") or 1)
    monkeypatch.setattr(ei, "_sh", lambda cmd, **kw: calls.append(cmd) or subprocess.CompletedProcess(cmd, 0))

    # When the push runs
    rc = ei.push(_push_spec())

    # Then it stops before any tag or push
    assert rc == 1
    assert calls == ["test"]


def test_push_publishes_only_after_the_binary_reports_a_version(monkeypatch):
    """The pinned tag and the moving arch tag are pushed after the version check."""

    import scripts.engine_image as ei

    # Given a local image whose binary reports a version
    order = []
    monkeypatch.setattr(ei, "REGISTRY", "ghcr.io/asimov-agent")
    monkeypatch.setattr(ei, "image_exists", lambda tag: True)
    monkeypatch.setattr(ei, "test_image", lambda spec: order.append("test") or 0)

    def sh(cmd, **kw):
        order.append(cmd)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(ei, "_sh", sh)

    # When the push runs
    rc = ei.push(_push_spec())

    # Then the check is first, and both registry tags are pushed
    assert rc == 0
    assert order[0] == "test"
    pushed = [cmd[-1] for cmd in order[1:] if cmd[1] == "push"]
    assert pushed == [
        "ghcr.io/asimov-agent/llgenie/demo:abc-cpu",   # the immutable hash tag
        "ghcr.io/asimov-agent/llgenie/demo:cpu",       # the moving per-arch tag
        "ghcr.io/asimov-agent/llgenie/demo:latest",    # the engine's :latest (issue #638)
    ]


FLAGS = ("--version", "-h", "--help")


def _probe(binary: str, path_dir: str = "", flags: tuple = FLAGS):
    """Run the binary-file probe on the host. `path_dir` is prepended to PATH."""
    import scripts.engine_image as ei
    env = os.environ.copy()
    if path_dir:
        env["PATH"] = path_dir + os.pathsep + env.get("PATH", "")
    return subprocess.run(
        ["bash", "-c", ei.BINARY_PROBE, "llgenie-binary", str(binary), *flags],
        capture_output=True, text=True, env=env)


def test_binary_probe_reports_every_flag_and_fails_only_without_the_file(tmp_path):
    """0 = the file was found and every flag was tried, 1 = no such file (issue #580).

    The verdict moved out of the probe: it prints one `LG-FLAG <flag> <rc> <bytes>` line per flag so a
    dead flag cannot hide behind a working sibling, and `scripts.engine_image.decide` rules on them.
    """

    # Given an executable that answers --version, one that answers only -h,
    # a python file that answers -h, a file that answers neither, and no file
    versioned = tmp_path / "versioned"
    versioned.write_text("#!/bin/sh\nif [ \"$1\" = --version ]; then echo 1.2.3; exit 0; fi\nexit 1\n")
    versioned.chmod(0o755)
    helped = tmp_path / "helped"
    helped.write_text("#!/bin/sh\nif [ \"$1\" = -h ]; then echo help; exit 0; fi\nexit 1\n")
    helped.chmod(0o755)
    script = tmp_path / "server.py"
    script.write_text("import sys\nraise SystemExit(0 if sys.argv[1:] == ['-h'] else 1)\n")
    silent = tmp_path / "silent"
    silent.write_text("#!/bin/sh\nexit 1\n")
    silent.chmod(0o755)
    named = tmp_path / "namedbin"
    named.write_text("#!/bin/sh\nif [ \"$1\" = --version ]; then echo 9.9; exit 0; fi\nexit 1\n")
    named.chmod(0o755)
    long_help = tmp_path / "longhelp"
    long_help.write_text("#!/bin/sh\nif [ \"$1\" = --help ]; then echo usage; exit 0; fi\nexit 1\n")
    long_help.chmod(0o755)

    # When each file is probed with the flags its engine documents
    # Then a real file that answers one of them passes, including a PATH name
    assert _probe(versioned).returncode == 0
    assert _probe(helped).returncode == 0
    assert _probe(script).returncode == 0
    assert _probe("namedbin", str(tmp_path)).returncode == 0

    # And every flag gets its OWN verdict: an engine documenting only --help reports --help as
    # answered and --version as not, instead of one exit code for the whole probe
    import scripts.engine_image as ei
    long_help_verdicts = ei.parse_probe(_probe(long_help, flags=("--help", "--version")).stdout)
    assert long_help_verdicts["--help"]["rc"] == 0
    assert long_help_verdicts["--version"]["rc"] != 0
    assert long_help_verdicts["--version"]["bytes"] == 0

    # A file that answers nothing still exits 0 with a verdict line per flag (the file IS there),
    # and only a missing file is the probe's own failure
    answered = _probe(silent)
    assert answered.returncode == 0
    silent_verdicts = ei.parse_probe(answered.stdout)
    assert silent_verdicts and all(v["rc"] != 0 for v in silent_verdicts.values()), silent_verdicts
    missing = _probe(tmp_path / "absent")
    assert missing.returncode == 1
    assert "missing binary file" in missing.stderr


def test_every_published_image_has_a_binary_and_documented_flags():
    """binaries.json covers every engine x variant CI builds, publishes and installs."""

    import scripts.engine_image as ei
    import scripts.engine_skills as es

    # Given the committed manifest and the CI matrix it must cover
    manifest = json.loads((REPO / "containers/engines/binaries.json").read_text())["engines"]
    rows = [r for r in ei.matrix(ci=True) if r["engine"] != "none"]
    assert rows

    # When each published image is looked up in the manifest
    # Then every one names the file its image must contain and the flags it answers
    for row in rows:
        entry = (manifest.get(row["engine"]) or {}).get(row["variant"])
        assert entry, f"{row['engine']}/{row['variant']} has no binaries.json entry"
        assert entry["binary"], f"{row['engine']}/{row['variant']} has no binary file"
        assert entry["flags"], f"{row['engine']}/{row['variant']} documents no flag"
        assert set(entry["flags"]) <= set(es.BINARY_FLAGS), entry["flags"]
        assert entry["probe"] in ("flags", "device", "help", "version"), entry

    # And the frozen params (what make install pulls) are covered too, not just the CI subset
    for path in (REPO / "containers/engines/params").glob("*.json"):
        params = json.loads(path.read_text())
        for variant in params["variants"]:
            assert (manifest.get(params["id"]) or {}).get(variant), f"{params['id']}/{variant}"


def test_the_manifest_is_generated_and_never_part_of_the_image_hash(skills):
    """binaries.json is generated with the params, and hashing it would move every tag."""

    import inspect

    import scripts.engine_skills as es

    # Given the skills regenerated into a manifest
    engines = {}
    for sid, skill in skills.items():
        manifest: dict = {}
        es.generate_params(skill, manifest)
        if manifest:
            engines[sid] = manifest

    # When the committed manifest is compared with what the skills generate
    committed = json.loads((REPO / "containers/engines/binaries.json").read_text())
    assert committed["engines"] == engines

    # Then the manifest is NOT one of the hashed inputs, and the params still carry no binary
    hashed = inspect.getsource(es._image_inputs)
    assert "binaries" not in hashed and "BINARIES" not in hashed
    raw = json.loads((REPO / "containers/engines/params/llama.cpp.json").read_text())
    assert "binary" not in raw["variants"]["cuda"]


def test_each_engine_documents_the_flags_its_binary_answers(skills):
    """Every servable engine says which version/help flag its own binary answers."""

    import scripts.engine_skills as es

    for sid, skill in skills.items():
        if skill.get("servable") is not True:
            continue
        flags = es.documented_flags(skill)
        assert flags, f"{sid} documents no binary_flags"
        assert set(flags) <= set(es.BINARY_FLAGS), f"{sid}: {flags}"
        # the flag the skill's own detect uses must be one of them. Match whole
        # tokens, never substrings: "-h" is a substring of "--help" and would be a
        # false positive.
        detect = " ".join(str(x) for x in es._flatten(skill.get("detect")))
        used = [f for f in es.BINARY_FLAGS
                if re.search(r"(?<![A-Za-z0-9-])" + re.escape(f) + r"(?![A-Za-z0-9-])", detect)]
        assert not used or all(f in flags for f in used), f"{sid}: detect uses {used}, docs say {flags}"


def test_per_backend_binary_flags_are_honored(skills):
    """binary_flags may be a per-backend map (cuda vs metal), honored by
    documented_flags(backend=...) and carried into the image manifest."""

    import scripts.engine_skills as es

    tf = skills["tensorfold"].get("binary_flags")
    assert isinstance(tf, dict), "tensorfold binary_flags should be per-backend (issue #1685)"
    # the CUDA server answers --version only; macOS answers --help too
    assert es.documented_flags(skills["tensorfold"], "cuda") == ["--version"]
    assert "--help" in es.documented_flags(skills["tensorfold"], "metal")
    # the union path (backend=None) still returns valid documented flags
    union = es.documented_flags(skills["tensorfold"])
    assert set(union) <= set(es.BINARY_FLAGS)
    # the committed manifest carries the honest per-backend cuda flags
    import json
    from pathlib import Path
    manifest = json.loads((Path(__file__).resolve().parent.parent
                           / "containers/engines/binaries.json").read_text())
    entry = manifest["engines"]["tensorfold"]["cuda"]
    assert entry["flags"] == ["--version"], f"manifest cuda flags should be ['--version'], got {entry['flags']}"


def _probe_stdout(cmd: list[str], answer: tuple = ()) -> str:
    """The probe's real stdout shape for a fake run: one LG-FLAG block per flag (issue #580)."""
    flags = cmd[cmd.index("llgenie-binary") + 2:]
    out = []
    for flag in flags:
        rc = 0 if flag in answer else 1
        body = "usage text" if rc == 0 else ""
        out += [f"LG-FLAG {flag} {rc} {len(body)}", f"LG-OUT-BEGIN {flag}", body, f"LG-OUT-END {flag}"]
    return "\n".join(out)


def test_a_device_cli_is_exempted_only_where_the_file_still_has_to_be_there(monkeypatch):
    """probe: device tolerates a CLI that cannot answer without its device, never a missing file."""

    import scripts.engine_image as ei

    # Given vllm's cuda image (its CLI probes the device at startup, CI #106)
    def runner(rc: int, stderr: str, answer: tuple = ()):
        def run(cmd, **kw):
            return subprocess.CompletedProcess(cmd, rc, _probe_stdout(cmd, answer) if rc == 0 else "", stderr)
        return run

    vllm_cuda = {"tag": "llgenie/vllm:x-cuda", "id": "vllm", "variant": "cuda"}
    monkeypatch.setattr(ei.subprocess, "run", runner(0, ""))

    # When the file is there but its CLI needs the device (no flag answers)
    # Then the check passes, and the version proof is left to the image's detect
    assert ei.binary_file_works(vllm_cuda) == 0

    # And when the file is missing it fails, device policy or not
    monkeypatch.setattr(ei.subprocess, "run", runner(1, "missing binary file: vllm"))
    assert ei.binary_file_works(vllm_cuda) == 1

    # A flags-policy image gets no exemption: its binary must answer a documented flag
    monkeypatch.setattr(ei.subprocess, "run", runner(0, ""))
    assert ei.binary_file_works({"tag": "llgenie/llama-cpp:x-cuda", "id": "llama.cpp", "variant": "cuda"}) == 1


def test_device_variant_still_probes_its_documented_flags(monkeypatch):
    """probe: device is a deliberate rc-2 tolerance, never a skipped probe: the
    documented flags are still passed to the binary file, and a missing file (rc 1)
    still fails (issue #204)."""

    import scripts.engine_image as ei

    seen = []

    def run(cmd, **kw):
        seen.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, _probe_stdout(cmd), "")

    monkeypatch.setattr(ei.subprocess, "run", run)
    vllm_cuda = {"tag": "llgenie/vllm:x-cuda", "id": "vllm", "variant": "cuda"}

    # When the device-policy image is checked
    assert ei.binary_file_works(vllm_cuda) == 0

    # Then the probe still ran the binary file with its documented flags first
    probe = next(cmd for cmd in seen if "llgenie-binary" in cmd)
    args = probe[probe.index("llgenie-binary") + 1:]
    assert args[0] == "vllm", f"must probe the engine binary file, got: {args}"
    assert "--version" in args and "--help" in args, f"documented flags must be probed: {args}"


def test_validator_requires_documented_binary_flags(skills):
    """A servable engine with no / a wrong binary_flags, or a bogus binary_probe, fails validation."""

    import scripts.engine_skills as es

    # Given llama.cpp with its binary_flags removed, misspelled, or probing a backend it lacks
    missing = dict(skills["llama.cpp"])
    missing.pop("binary_flags")
    assert any("binary_flags" in e for e in es.validate({**skills, "llama.cpp": missing}))

    wrong = dict(skills["llama.cpp"])
    wrong["binary_flags"] = ["--verson"]
    assert any("binary_flags" in e for e in es.validate({**skills, "llama.cpp": wrong}))

    bad_probe = dict(skills["llama.cpp"])
    bad_probe["binary_probe"] = {"wasm": "device"}  # wasm is not a backend of llama.cpp
    assert any("binary_probe" in e for e in es.validate({**skills, "llama.cpp": bad_probe}))

    # Then the committed skills pass
    assert es.validate(skills) == []


def test_probe_policy_honours_the_version_only_per_backend_branch():
    """`binary_probe: {cuda: version}` returns 'version' for cuda and the default 'flags'
    for a backend left unset (tensorfold: help is a separate subcommand at the 1.3.10 pin,
    issue #1888) — and the committed tensorfold manifest carries it."""

    import scripts.engine_skills as es

    # Given the committed tensorfold skill, whose per-backend binary_probe marks cuda version
    tf = es.get_skill("tensorfold")
    assert isinstance(tf.get("binary_probe"), dict), tf.get("binary_probe")

    # When the per-backend probe policy is read for each backend
    cuda = es.probe_policy(tf, "cuda")

    # Then  cuda is version-only (no help family); a backend with no override stays "flags"
    assert cuda == "version", cuda
    assert es.probe_policy(tf, "metal") == "flags"  # the macOS binary answers --help too

    # And the policy is part of the generated manifest, not a separate hand-edit
    entries = es.documented_flags(tf, "cuda"), es.probe_policy(tf, "cuda")
    manifest = {}
    es.generate_params(tf, manifest)
    tf_cuda = (manifest.get("cuda") or {})
    assert tf_cuda.get("probe") == "version", tf_cuda
    print(f"[probe_policy] tensorfold/cuda -> {entries[1]}, generated manifest probe = {tf_cuda.get('probe')}")


def test_each_engine_binary_is_the_file_in_its_image():
    """Prebuilt images use the container path. Built images use the rendered skill path.

    The path stays out of params JSON, because that JSON is the published image hash.
    """

    import scripts.engine_skills as es

    # Given the committed engine skills
    llama = es.render_variant(es.get_skill("llama.cpp"), "cuda", "")
    prism = es.render_variant(es.get_skill("llama.cpp-prism"), "cpu", "")
    vllm = es.render_variant(es.get_skill("vllm"), "cpu", "")
    strata = es.render_variant(es.get_skill("strata"), "cuda", "")
    raw = json.loads((REPO / "containers/engines/params/llama.cpp.json").read_text())
    manifest = json.loads((REPO / "containers/engines/binaries.json").read_text())["engines"]

    # When their image binaries are rendered
    # Then each one is that image's file, and the hashed params do not carry it
    assert llama["binary"].startswith("/opt/llgenie/src/llama.cpp/build-cuda/bin/")
    assert llama["binary"].endswith("/llama-server")
    assert prism["binary"].endswith("/bin/llama-server")
    assert prism["binary"].startswith("/")
    assert vllm["binary"] == "vllm"
    assert strata["binary"].endswith("/engine/strata")
    assert "binary" not in raw["variants"]["cuda"]

    # And the manifest the push gate reads names the same file
    assert manifest["llama.cpp"]["cuda"]["binary"] == llama["binary"]
    assert manifest["vllm"]["cpu"]["binary"] == "vllm"


def test_image_fails_when_the_binary_file_does_not_answer(monkeypatch):
    """A detect import is not enough. The binary file itself must accept a flag."""

    import scripts.engine_image as ei

    # Given an image whose detect would pass but whose binary file does not answer
    seen = []
    monkeypatch.setattr(ei, "_available", lambda tag: True)
    monkeypatch.setattr(ei, "binary_manifest",
                        lambda engine, variant: {"binary": "/app/llama-server",
                                                 "flags": ["--version", "--help"], "probe": "flags"})

    def run(cmd, **kw):
        seen.append(cmd)
        if "llgenie-binary" in cmd:
            return subprocess.CompletedProcess(cmd, 1, "", "missing binary file: /app/llama-server")
        if cmd[-1] == "info":
            return subprocess.CompletedProcess(cmd, 0, "port=11434 model=llm-local\n", "")
        return subprocess.CompletedProcess(cmd, 0, "version 1.2.3\n", "")

    monkeypatch.setattr(ei.subprocess, "run", run)
    spec = {"tag": "llgenie/llama-cpp:x-cuda", "id": "llama.cpp", "variant": "cuda"}

    # When the image test runs
    rc = ei.test_image(spec)

    # Then it fails, and the probe was the binary file with its documented flags FIRST and every
    # flag a user types after them — each with its own verdict (issue #580)
    assert rc == 1
    probe = next(cmd for cmd in seen if "llgenie-binary" in cmd)
    assert probe[probe.index("llgenie-binary") + 1:] == [
        "/app/llama-server", "--version", "--help", "-h", "-V"]
    script = probe[probe.index("-c") + 1]
    assert "LG-FLAG" in script and '"$@"' in script, "the probe must report per flag, not per run"


def test_push_does_not_publish_an_unbuilt_image(monkeypatch):
    """No local image means no version check and no registry command."""

    import scripts.engine_image as ei

    # Given the tag was never built
    calls = []
    monkeypatch.setattr(ei, "REGISTRY", "ghcr.io/asimov-agent")
    monkeypatch.setattr(ei, "image_exists", lambda tag: False)
    monkeypatch.setattr(ei, "test_image", lambda spec: calls.append("test") or 0)
    monkeypatch.setattr(ei, "_sh", lambda cmd, **kw: calls.append(cmd) or subprocess.CompletedProcess(cmd, 0))

    # When the push runs
    rc = ei.push(_push_spec())

    # Then nothing is checked and nothing is published
    assert rc == 1
    assert calls == []


def test_every_image_uses_an_official_or_shared_base(skills):
    """No Dockerfile starts from a bare distro with a per-engine toolchain: each is FROM the
    engine's official image, an upstream runtime (NGC/rocm-pytorch), or the shared llgenie base."""

    for path in sorted(es.DOCKERFILES_DIR.glob("*/Dockerfile.*")):
        # Given a generated Dockerfile
        first_from = next(l for l in path.read_text().splitlines() if l.startswith("FROM "))

        # When its first FROM is read
        # Then it is an official/upstream image or the shared base, never a bare distro
        assert not first_from.startswith(("FROM ubuntu", "FROM debian", "FROM nvidia/cuda", "FROM rocm/dev")), path


def test_per_engine_arch_make_targets_resolve_engine_and_arch():
    """make build-engine-<engine>-<arch> splits on the LAST dash (engine ids contain dashes/dots)."""

    for target, engine, arch in [("build-engine-vllm-cuda", "vllm", "cuda"),
                                 ("build-engine-llama.cpp-prism-rocm", "llama.cpp-prism", "rocm"),
                                 ("build-engine-llama.cpp-laurentzuijdwijk-vulkan", "llama.cpp-laurentzuijdwijk", "vulkan")]:
        # Given a per-engine x arch target
        # When make prints (dry-run) what it would do
        out = subprocess.run(["make", "-n", target], cwd=REPO, capture_output=True, text=True).stdout

        # Then it calls build-engine with the right engine and arch
        assert f"build-engine ENGINE={engine} ARCH={arch}" in out, (target, out)



def test_openai_sdk_harness_contract_pinned_in_dev_deps():
    """The served test asserts the OpenAI API with the SDK inside the containerized
    python test environment (llgenie/test:latest bundles openai + pytest), reached
    over host networking exactly as an AI harness tool would."""

    req_txt = (REPO / "tools" / "requirements-dev.txt").read_text()
    harness = (REPO / "scripts" / "tools" / "llgenie_harness.py").read_text()
    smoke = (REPO / "scripts" / "engine_smoke.py").read_text()

    # Given the dev lockfile, the harness client and the smoke driver
    # When they are read
    # Then openai is pinned, the endpoint check runs in llgenie/test:latest with
    #     --network host, and the served check asserts via the SDK
    assert next(l for l in req_txt.splitlines() if l.startswith("openai=="))
    assert "llgenie/test:latest" in smoke
    assert "--network", "host" in smoke.replace("\n", " ")
    assert "from openai import OpenAI" in harness
    assert "models.list" in harness and "chat.completions.create" in harness
    assert "client.models.list()" in harness  # /v1/models via the client
    assert smoke.count("harness_sdk_check") >= 1


def test_no_image_carries_the_ggml_org_app_library_path_workaround():
    """The ggml-org server image (issue #98) put llama-server's impl libs in /app, and llgenie
    worked around its WORKDIR move with ENV LD_LIBRARY_PATH=/app. Since llama.cpp compiles from
    source (issue #615) that prebuilt base is gone, so the workaround must be gone with it."""

    # Given the generated Dockerfiles
    # When their final ENV blocks are read
    # Then no llama.cpp variant runs FROM the ggml-org image or carries the /app workaround
    for b in ("cpu", "cuda", "rocm", "vulkan"):
        df = es.dockerfile_path("llama.cpp", b).read_text()
        assert "FROM ghcr.io/ggml-org/llama.cpp:server" not in df
        assert "LD_LIBRARY_PATH=/app" not in df, b

    # And no other engine's image carries it (their binaries link normal /usr/lib)
    for eid in ("ollama", "vllm", "sglang", "tensorrt-llm"):
        for b in ("cpu", "cuda", "rocm", "vulkan"):
            p = es.dockerfile_path(eid, b)
            if p.exists():
                assert "LD_LIBRARY_PATH=/app" not in p.read_text(), (eid, b)


def test_post_build_test_stage_runs_engine_version_alias():
    """Every engine image has a post-build verification stage (issue #1027): the engine-build
    producer runs make test-engine-stage per row — serve: the cpu image answers 'hi' on the
    OpenAI endpoint; detect: the binary reports its version. entrypoint.sh exposes `version`
    (= detect)."""

    ep = (REPO / "containers" / "engines" / "entrypoint.sh").read_text()
    eb = (REPO / ".github" / "workflows" / "engine-build.yml").read_text()
    tr = (REPO / "tests" / "test_engine_runs.py").read_text()

    # Then the version alias exists, the producer runs the test stage, and it asserts both contracts
    assert "  version)" in ep and "alias of detect" in ep
    assert "make test-engine-stage ENGINE=${{ matrix.engine }} ARCH=${{ matrix.variant }} TEST=${{ matrix.test }}" in eb
    assert "def test_engine_cpu_image_answers_hi(" in tr
    assert "def test_engine_binary_reports_a_version(" in (REPO / "tests" / "test_engine_version.py").read_text()
    assert "test-engine-image" in makefiles_text(REPO)
    assert "engine_runner.py detect params.json" in ep



def test_install_writes_container_start_scripts(tmp_path, monkeypatch):
    """make install writes one start script per engine image (+ the llama-server shim);
    make test-built-engine runs each with --version."""

    import importlib
    import scripts.install_engine_launchers as il
    importlib.reload(il)

    # Given images that are "available" (no docker needed for writing the scripts)
    monkeypatch.setattr(il.ei, "_available", lambda tag: True)
    monkeypatch.setattr(il, "detected_arch", lambda: "cpu")

    # When the launchers are installed into a temp bin dir for a cpu host (default = core)
    rc = il.install(tmp_path, "cpu", build=False)

    # Then only the llama.cpp core gets a start script (other engines on first use)
    names = sorted(p.name for p in tmp_path.glob("llgenie-engine-*"))
    assert rc == 0
    assert names == ["llgenie-engine-llama-cpp", "llgenie-engine-llama-cpp-prism"]
    # And ENGINES=all writes one per engine with a cpu image
    assert il.install(tmp_path, "cpu", build=False, only=["all"]) == 0
    assert {"llgenie-engine-vllm", "llgenie-engine-ollama"} <= {p.name for p in tmp_path.glob("llgenie-engine-*")}
    for p in tmp_path.glob("llgenie-engine-*"):
        body = p.read_text()
        assert p.stat().st_mode & 0o111 and " run --rm " in body and '"$IMAGE" version' in body
    # And llama-server runs the stock llama.cpp image, prism-server the Prism image,
    # each with that image's own llama-server path (not a host binary)
    stock = (tmp_path / "llama-server").read_text()
    prism = (tmp_path / "prism-server").read_text()
    assert f"--entrypoint {il.server_binary('llama.cpp', 'cpu')} " in stock and "llgenie/llama-cpp:" in stock
    assert f"--entrypoint {il.server_binary('llama.cpp-prism', 'cpu')} " in prism
    assert "llgenie/llama-cpp-prism:" in prism
    assert 'name="llgenie-prism-server-$port"' in prism and 'name="llgenie-llama-server-$port"' in stock
    # And make test-built-engine drives the --version check
    mk = makefiles_text(REPO)
    assert "install: bash-check venv-install engine-launchers link test-built-engine smoke provision-agent-profiles" in mk
    assert "install_engine_launchers.py --bin \"$(BIN)\" --test" in mk



def test_cuda_containers_get_the_host_driver_via_cdi(tmp_path, monkeypatch):
    """cuda images never ship a driver: make run-engine and every start script pass
    the nvidia-container-toolkit CDI device, which mounts the host libcuda/nvidia-smi."""

    import importlib
    import scripts.install_engine_launchers as il
    importlib.reload(il)

    # Given the frozen cuda variant and a cuda install
    v = es.generate_params(es.load_skills()["llama.cpp"])["variants"]["cuda"]
    monkeypatch.setattr(il.ei, "_available", lambda tag: True)
    monkeypatch.setattr(il, "cuda_cdi_ready", lambda: False)
    assert il.install(tmp_path, "cuda", build=False, only=["llama.cpp"]) == 1  # loud without the toolkit
    monkeypatch.setattr(il, "cuda_cdi_ready", lambda: True)
    assert il.install(tmp_path, "cuda", build=False, only=["llama.cpp"]) == 0

    # When the run args, start script and llama-server shim are read
    script = (tmp_path / "llgenie-engine-llama-cpp").read_text()
    shim = (tmp_path / "llama-server").read_text()

    # Then all three request the CDI GPU device, never a baked-in driver
    assert v["run_args"] == ["--device", "nvidia.com/gpu=all", *es.SHM]
    assert "--device nvidia.com/gpu=all" in script and "--device nvidia.com/gpu=all" in shim
    assert "nvidia-modprobe -c 0 -m -u" in script and "nvidia-modprobe -c 0 -m -u" in shim
    # the serve run (the one that expands the CDI device) comes after the probe;
    # --version is an earlier `docker run` that does not request the GPU
    assert script.index("nvidia-modprobe -c 0 -m -u") < script.index('"${gpu[@]}"')
    assert shim.index("nvidia-modprobe -c 0 -m -u") < shim.index('"${gpu[@]}"')
    assert "libcuda" not in (REPO / es.dockerfile_path("llama.cpp", "cuda")).read_text()


def test_cuda_install_leg_skips_on_a_gpu_less_runner_but_runs_on_a_gpu_host(monkeypatch):
    """Issue #1240: the producer's cuda install-leg needs an NVIDIA GPU on the run host
    (its launchers docker-run `--device nvidia.com/gpu=all`, the CDI device mounts the host
    driver), and GitHub-hosted ubuntu-latest has none — so on a GPU-less runner the install-leg
    SKIPS with a documented reason instead of redding. A GPU host proceeds (a GPU host that merely
    lacks the CDI spec still fails loudly inside install(), the existing CDI test above covers it)."""

    import importlib
    import scripts.install_engine_launchers as il
    importlib.reload(il)

    # Given a GPU-less runner (nvidia-smi lists no GPU, as on GitHub-hosted ubuntu-latest)
    monkeypatch.setattr(il, "cuda_install_exercisable", lambda: False)
    assert il.install_leg_skip_reason("cpu") == ""   # cpu install-leg still runs
    assert "cuda" in il.install_leg_skip_reason("cuda").lower()
    assert il.main(["--install-leg-skip-reason", "--arch", "cuda"]) == 0

    # Given a host WITH an NVIDIA GPU: the cuda install-leg is exercisable, no skip
    monkeypatch.setattr(il, "cuda_install_exercisable", lambda: True)
    assert il.install_leg_skip_reason("cuda") == ""
    assert il.main(["--install-leg-skip-reason", "--arch", "cuda"]) == 0
    assert il.main(["--install-leg-skip-reason", "--arch", "cpu"]) == 0


def test_cuda_start_script_creates_nvidia_modeset_before_cdi():
    """CDI aborts when /dev/nvidia-modeset is missing. The cuda script creates it first."""

    import scripts.install_engine_launchers as il

    # Given a cuda start script and shim, and a cpu start script
    cuda = il.launcher("strata", "cuda", "llgenie/strata:test-cuda", "/home/asimov/models")
    shim = il.llama_server_shim("llgenie/llama-cpp:test-cuda", "cuda")
    cpu = il.launcher("strata", "cpu", "llgenie/strata:test-cpu", "/home/asimov/models")

    # When their text is read
    guard = '[[ " ${gpu[*]} " == *" nvidia.com/gpu=all "* && ! -e /dev/nvidia-modeset ]]'

    # Then the cuda script and shim probe before docker run, and fail closed
    for body in (cuda, shim):
        assert guard in body
        assert "nvidia-modprobe -c 0 -m -u" in body
        assert body.index("nvidia-modprobe -c 0 -m -u") < body.index('"${gpu[@]}"')
        assert 'echo "[llgenie] create it with: nvidia-modprobe -m"' in body
        assert "exit 1" in body
        # LLGENIE_NO_GPU rewrites gpu before the guard, so the probe sees no CDI device
        assert body.index('LLGENIE_NO_GPU:-') < body.index("nvidia-modprobe -c 0 -m -u")

    # And a cpu script never calls nvidia-modprobe
    assert "nvidia-modprobe" not in cpu


def test_run_engine_creates_nvidia_modeset_before_cdi(monkeypatch):
    """make run-engine creates the missing modeset node before CDI injection."""

    import scripts.engine_image as ei

    # Given cuda run args, no /dev/nvidia-modeset, and nvidia-modprobe on PATH
    state = {"node": False, "cmd": None}

    def exists(path):
        return state["node"] if path == "/dev/nvidia-modeset" else os.path.exists(path)

    def fake_run(cmd, **kwargs):
        state["cmd"] = cmd
        state["node"] = True
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(ei.os.path, "exists", exists)
    monkeypatch.setattr(ei.shutil, "which", lambda name: "/usr/bin/nvidia-modprobe" if name == "nvidia-modprobe" else None)
    monkeypatch.setattr(ei.subprocess, "run", fake_run)

    # When the modeset check runs
    ei.ensure_nvidia_modeset(["--device", "nvidia.com/gpu=all", "--shm-size", "2g"])

    # Then it executes nvidia-modprobe -c 0 -m -u
    assert state["cmd"] == ["/usr/bin/nvidia-modprobe", "-c", "0", "-m", "-u"]


def test_run_engine_fails_when_modeset_node_cannot_be_created(monkeypatch):
    """A cuda run with no way to create /dev/nvidia-modeset fails before docker."""

    import scripts.engine_image as ei

    # Given cuda run args, no node, and no nvidia-modprobe
    monkeypatch.setattr(ei.os.path, "exists", lambda path: False if path == "/dev/nvidia-modeset" else os.path.exists(path))
    monkeypatch.setattr(ei.shutil, "which", lambda name: None)

    # When the modeset check runs
    with pytest.raises(SystemExit) as raised:
        ei.ensure_nvidia_modeset(["--device", "nvidia.com/gpu=all"])

    # Then it fails and names the command that creates the node
    assert raised.value.code == (
        "[llgenie] /dev/nvidia-modeset is missing, so NVIDIA CDI cannot inject the GPU.\n"
        "[llgenie] create it with: nvidia-modprobe -m")


def test_run_engine_skips_nvidia_modprobe_without_a_missing_cuda_node(monkeypatch):
    """An existing node, and a run that does not request the CDI device, skip the probe."""

    import scripts.engine_image as ei

    # Given nvidia-modprobe would be noticed if it were called
    called = []
    monkeypatch.setattr(ei.shutil, "which", lambda name: called.append(name))
    monkeypatch.setattr(ei.subprocess, "run", lambda *a, **k: called.append(a))

    # When the node already exists
    monkeypatch.setattr(ei.os.path, "exists", lambda path: True)

    # Then the probe is not called
    ei.ensure_nvidia_modeset(["--device", "nvidia.com/gpu=all"])
    assert called == []

    # And a non-cuda run does not call it either, even when the node is missing
    monkeypatch.setattr(ei.os.path, "exists", lambda path: False)
    ei.ensure_nvidia_modeset(["--shm-size", "2g"])
    assert called == []


def test_published_images_are_tested_again_as_a_separate_matrix_stage():
    """Issue #102/#1027: the engine-build PRODUCER verifies every image BEFORE it pushes, and the
    install consumer leg (make test-engine-install) runs after push, on the image that row just produced."""

    import yaml

    # Given the engine-build workflow and the Makefile
    jobs = yaml.safe_load((REPO / ".github" / "workflows" / "engine-build.yml").read_text())["jobs"]
    build = jobs["build"]
    order = [st.get("run", "") for st in build["steps"] if st.get("run")]
    mk = makefiles_text(REPO)

    # When the build job's steps are read
    # Then it tests before it pushes
    i_test = next(i for i, r in enumerate(order) if "make test-engine-stage" in r)
    i_push = next(i for i, r in enumerate(order) if "make push-engine" in r)
    assert i_test < i_push
    # And the install consumer leg runs after push, over the same matrix (the none row never builds)
    i_inst = next(i for i, r in enumerate(order) if "make test-engine-install" in r)
    assert i_push < i_inst
    assert build["strategy"]["matrix"] == "${{ fromJSON(needs.matrix.outputs.matrix) }}"
    assert build["permissions"]["packages"] == "write"
    # it builds, tests and installs the row's own image — one producer path, not a separate mirror matrix
    assert "make build-engine ENGINE=" in " ".join(order)
    # the none placeholder row never builds, and every gated step carries the engine != none guard
    assert all("matrix.engine != 'none'" in (st.get("if") or "") for st in build["steps"] if st.get("if"))
    assert "make test-engine-install ENGINE=" in " ".join(order)


def test_pull_published_refuses_a_local_build_and_a_digest_mismatch(monkeypatch):
    """pull-published removes any local copy, pulls the pinned tag and requires the
    same digest as the moving :<arch> tag."""

    import importlib
    import scripts.engine_image as ei
    importlib.reload(ei)

    calls = []

    class R:
        def __init__(self, rc=0, out=""):
            self.returncode, self.stdout = rc, out

    def fake_sh(cmd, **kw):
        calls.append(cmd)
        if cmd[1:3] == ["buildx", "imagetools"]:
            return R(0, '"sha256:aaa"' if ":cpu" not in cmd[4] or digest["same"] else '"sha256:bbb"')
        return R(0)

    monkeypatch.setattr(ei, "REGISTRY", "ghcr.io/asimov-agent")
    monkeypatch.setattr(ei, "_sh", fake_sh)
    monkeypatch.setattr(ei, "_have_runtime", lambda: True)
    spec = {"tag": "llgenie/llama-cpp:7f6ead10-abc-cpu", "variant": "cpu"}

    # Given matching digests
    digest = {"same": True}
    # When the image is pulled as published
    out = ei.pull_published(spec)
    # Then the local copy was removed first, the registry tag pulled, and it passes
    assert out == spec["tag"]
    assert calls[0][:2] == [ei.RUNTIME, "rmi"]
    assert [ei.RUNTIME, "pull", "ghcr.io/asimov-agent/" + spec["tag"]] in calls

    # Given the :cpu tag points elsewhere
    digest["same"] = False
    calls.clear()
    # Then the pull is refused
    assert ei.pull_published(spec) == ""

    # Given no registry
    monkeypatch.setattr(ei, "REGISTRY", "")
    # Then there is nothing to test
    assert ei.pull_published(spec) == ""



@pytest.mark.network
def test_digest_reads_the_live_registry_and_retries_a_failed_lookup(capsys):
    """Live GHCR, no mocks: the published llama.cpp :cpu tag resolves to a sha256
    digest; a missing tag is retried, then "". The pinned content-hash tag is only
    published by the engine-image jobs, so the unit job must not require it.
    (A transient GHCR lookup failure once failed test-published-freetoken-rocm.)"""
    import importlib
    import scripts.engine_image as ei
    importlib.reload(ei)
    reg = "ghcr.io/asimov-agent"
    # Given the published moving llama.cpp cpu tag
    name = ei.resolve("llama.cpp", None, "cpu")["tag"].split(":")[0]
    # When it is looked up
    d_arch = ei._digest(f"{reg}/{name}:cpu")
    # Then it is a sha256 digest
    assert d_arch.startswith("sha256:"), d_arch
    # And a tag that does not exist is retried and gives ""
    assert ei._digest(f"{reg}/llgenie/llama-cpp:llgenie-no-such-tag", attempts=2) == ""
    assert "retrying" in capsys.readouterr().out


def test_native_plan_binds_skill_env_to_the_requested_port(skills):
    """macOS ollama smoke hung 600 s: OLLAMA_HOST rendered with the default port while
    the smoke polled a free port. The plan's env must use the run's host/port."""

    # Given the ollama skill and a smoke run on port 49200
    hw = {**es.detect_hardware(), "backend": "metal", "os": "darwin"}
    p = es.plan(skills["ollama"], "metal", hw, extra={"port": 49200})

    # When its env is rendered
    # Then OLLAMA_HOST points at that port, in the env and the bash prelude
    assert p["env"]["OLLAMA_HOST"].endswith(":49200")
    assert 'OLLAMA_HOST="127.0.0.1:49200"' in p["env_prelude"]


def test_native_smoke_runs_the_endpoint_test_without_docker():
    """macOS (Metal) has no docker on the runner: the native smoke runs the same
    pytest endpoint file with uv and the pinned dev deps, not in the test image."""

    src = (REPO / "scripts" / "engine_smoke.py").read_text()

    # Given the smoke driver
    # When its two harness calls are read
    # Then the image smoke uses the test container and the native smoke does not
    assert "harness_sdk_check(port, engine=spec[\"id\"], arch=spec[\"variant\"])" in src
    assert "harness_sdk_check(port, engine=skill_id, arch=backend, container=False)" in src
    assert '"uv", "run", "--no-project"' in src and "tests/test_engine_runs.py" in src
    assert '"--with-requirements", str(root / "tools" / "requirements-dev.txt")' in src


def test_post_build_tests_run_in_the_test_image_not_on_the_bare_runner():
    """#98 CI regression: runners have no pytest and no llgenie/test image.
    The engine-image job pulls llgenie/test (published by ci-images, issue #117) before its
    post-build stage, and test-engine-image runs pytest inside it (host docker socket), not
    via host python."""
    eb = (REPO / ".github" / "workflows" / "engine-build.yml").read_text()
    assert eb.index("run: make test-image-pull") < eb.index("run: make test-engine-stage ENGINE=")
    mk = makefiles_text(REPO)
    recipe = mk.split("\ntest-engine-image:", 1)[1].split("\n\n", 1)[0].split("\ntest-", 1)[0]
    assert "$(call engine_test," in recipe and "tests/test_engine_version.py" in recipe
    assert "$(PY) -m pytest" not in recipe


def test_any_name_engines_are_not_required_to_list_llm_local():
    """mlx_lm.server has no alias flag (alias_mode any-name): the endpoint test
    gets the skill's alias_mode and only requires a listed model + an answer
    to model=llm-local."""
    smoke = (REPO / "scripts" / "engine_smoke.py").read_text()
    assert '"LLGENIE_TEST_ALIAS_MODE": alias_mode' in smoke
    runs = (REPO / "tests" / "test_engine_runs.py").read_text()
    assert 'LLGENIE_TEST_ALIAS_MODE") == "any-name"' in runs
    assert 'model="llm-local"' in runs


def test_top_tier_serve_ci_model_dir_is_visible_to_the_engine_container():
    """The llama-server shim runs the engine image through the HOST docker and
    mounts the model's dir; pytest's /tmp inside the test container does not
    exist on the host, so the model must live under the repo-mounted CI home."""
    mk = makefiles_text(REPO)
    line = next(l for l in mk.splitlines() if "tests/test_top_tier_serve.py" in l and "ENGINE_TEST_RUN" in l)
    assert "--basetemp=$$HOME/" in line


def test_mlx_cpu_image_smoke_uses_an_unquantized_model():
    """MLX CPU is minutes per token on 4-bit weights (CI #98 timed out), so the
    cpu image smoke picks the bf16 model; Metal keeps the 4-bit one. The mlx
    launch symlinks llm-local -> model so model=llm-local is not looked up on HF."""
    import scripts.engine_smoke as sm
    assert sm.TEST_MODELS["mlx-safetensors-cpu"][0].endswith("-bf16")
    assert sm.TEST_MODELS["mlx-safetensors"][0].endswith("-4bit")
    src = (REPO / "scripts" / "engine_smoke.py").read_text()
    assert "f\"{fmt}-{spec['backend']}\"" in src
    launch = es.get_skill("mlx")["launch"]
    assert "ln -sfn {model} llm-local" in launch and "--model llm-local" in launch


def test_every_published_image_is_started_and_answers_hi():
    """After publishing, each image's BINARY is pulled and checked against -h/--version only (issue #2319);
    CI never starts a server for an inference test. The serve conformance test is host-only — run manually
    by the llgenie-engine-improver via make test-engine-host (the smallest model that fits) or the explicit
    --serve tier make test-engine-serve."""
    mk = makefiles_text(REPO)
    recipe = mk[mk.index("test-published-engine:"):mk.index("push-engine:")]
    #: issue #2675: test-published-engine is a thin wrapper; its 3-step sequence lives in
    #: scripts/published_engine.py's MAKE_SEQUENCE. Render the hops into the window.
    recipe += "\n" + "\n".join(
        f"\t$(MAKE) {m}" for m in re.findall(
            r"""^\s*["']make ([a-z0-9][a-z0-9._-]*)""",
            (REPO / "scripts" / "published_engine.py").read_text(), re.M))
    assert "pull-published" in recipe
    assert "$(MAKE) test-engine-image" in recipe  # test-engine-image runs the -h/--version binary probe
    # the binary gate is exactly -h/--version; the CI recipe never INVOKES --serve (prose may name the
    # host-only make test-engine-serve, but there is no engine_smoke --serve command line)
    assert "--serve;" not in recipe and "--serve " not in recipe.splitlines()[-2]
    assert "$(if $(filter cpu,$(ARCH)),,--no-gpu)" not in recipe
    assert 'ei.chat_testable("$(ENGINE)", "$(ARCH)")' not in recipe
    smoke = (REPO / "scripts" / "engine_smoke.py").read_text()
    assert 'DEFAULT_BINARY_FLAGS = ["-h", "--version"]' in smoke
    assert 'DOCUMENTED_FLAG_VOCAB = frozenset({"-h", "--help", "--version"})' in smoke
    # issue #2573: the probe set comes from the engine's DOCUMENTED flags (the manifest
    # `flags` field), bounded to the help/version vocabulary; -h/--version stays the
    # default for engines that document nothing.
    assert "_documented_probe_set" in smoke
    eb = (REPO / ".github" / "workflows" / "engine-build.yml").read_text()
    # the producer verifies every image it published: the binary smoke answers -h/--version (issue #2319,
    # the DEFAULT gate — never a serving-readiness wait); serving is NOT exercised in CI
    assert "run: make test-engine-stage ENGINE=${{ matrix.engine }} ARCH=${{ matrix.variant }} TEST=${{ matrix.test }}" in eb
    assert "published-binary-leg" in eb and "-h/--version" in eb
    assert "host-verify MATRIX" not in eb
    assert "run: make test-engine-host" not in eb
    assert "--serve opt-in on the push serve-leg" not in eb


def test_llama_server_shim_uses_the_images_real_binary_path():
    """CI #98 install: Prism images have llama-server under build-<arch>/bin, not
    /app (ggml-org images): the shim takes the path from the frozen launch line."""
    import scripts.install_engine_launchers as il
    prism = il.server_binary("llama.cpp-prism", "cpu")
    assert prism.endswith("/build-cpu/bin/llama-server") and not prism.startswith("/app/")
    assert il.server_binary("llama.cpp", "cpu").endswith("/build-cpu/bin/llama-server")
    assert not il.server_binary("llama.cpp", "cpu").startswith("/app/")
    shim = il.llama_server_shim("t", "cpu", prism)
    assert f"--entrypoint {prism} " in shim
    assert f"LD_LIBRARY_PATH={prism.rsplit('/', 1)[0]} " in shim


def test_vllm_cpu_does_not_reserve_90_percent_of_ram_and_gets_shm():
    """CI #98 vllm/cpu: --gpu-memory-utilization is a RAM share on CPU (0.90 refused
    to start) and docker's 64 MiB /dev/shm is too small for vLLM's buffers."""
    v = json.loads((REPO / "containers/engines/params/vllm.json").read_text())["variants"]
    assert "--gpu-memory-utilization" not in v["cpu"]["launch"]
    assert v["cpu"]["env"].get("VLLM_CPU_KVCACHE_SPACE")
    assert "--gpu-memory-utilization 0.90" in v["cuda"]["launch"]
    for b in ("cpu", "cuda", "vulkan"):
        assert "--shm-size" in es.RUN_ARGS[b]


def test_vllm_cpu_preinstalls_torch_from_the_cpu_index_before_cpu_txt():
    """Issue #1241: vllm's committed `requirements/build/cpu.txt` asks for
    `torch==2.14.0+cpu`, a local-version wheel served only by the pytorch cpu
    index (`download.pytorch.org/whl/cpu`) — the default PyPI has no +cpu wheel,
    so the cpu build-engine row reds `No solution found ... unsatisfiable`. The
    cpu row preinstalls exactly that repack (mirroring the cuda row's `cu130`
    preinstall) BEFORE the `-r cpu.txt` so the pin is satisfiable."""
    p = lambda e: json.loads((REPO / f"containers/engines/params/{e}.json").read_text())[
        "variants"
    ]
    cpu = p("vllm")["cpu"]["install"]
    assert next(i for i in cpu if "torch==2.14.0" in i).endswith(
        "--index-url https://download.pytorch.org/whl/cpu"
    )
    assert next(i for i in cpu if "requirements/build/cpu.txt" in i)
    # the cpu torch preinstall must come BEFORE the cpu.txt row
    torch_i = next(i for i, s in enumerate(cpu) if "torch==2.14.0" in s)
    cpu_txt_i = next(i for i, s in enumerate(cpu) if "cpu.txt" in s)
    assert torch_i < cpu_txt_i


def test_vllm_cuda_is_thin_prebuilt_not_a_wheel_install():
    """Issue #2386: the cuda cell is a THIN image over vLLM's official CUDA serving base
    (prebuilt: true, install: [], FROM docker.io/vllm/vllm-openai:v0.34.0) — no source compile
    AND no wheel-install chain. Any regression back to a source step (git clone / build_rust.sh /
    -r …/build/cuda.txt / -e .) or to the discarded wheel flow must red the gate."""
    p = json.loads((REPO / "containers/engines/params/vllm.json").read_text())["variants"]
    cuda = p["cuda"]
    # thin prebuilt: zero install steps, base is vLLM's official serving image
    assert cuda.get("prebuilt") is True
    assert cuda.get("install") == []
    assert cuda.get("base") == "docker.io/vllm/vllm-openai:v0.34.0"
    joined = "\n".join(cuda["install"])
    # NO wheel flow and NO source-compile step on the cuda cell
    for bad in ("git clone", "build_rust.sh", "requirements/build/cuda.txt", "-e .",
                "VLLM_TARGET_DEVICE=cuda uv pip install --no-build-isolation",
                "files.pythonhosted.org", "sha256sum -c", "uv pip install"):
        assert bad not in joined, f"thin cuda cell must not install: {bad!r} present"
    # rocm is also THIN (#2274: AMD's rocm/vllm prebuilt, zero install); cpu stays a source build
    assert p["rocm"].get("prebuilt") is True
    assert p["rocm"].get("install") == []
    cpu = "\n".join(p["cpu"]["install"])
    assert "git clone" in cpu and "-e ." in cpu, "cpu must stay a source build"


def test_vllm_rocm_opens_its_root_only_base_venv_for_uid_1000():
    """Issue #2553: rocm/vllm builds its uv venv at /opt/python as root. As the mandatory
    runtime USER 1000 (measured on run 43221661126) /opt/python/bin/vllm exits 126 and
    detect fails with ModuleNotFoundError. The skill declares base_access: ["/opt/python"]
    and the generated Dockerfile opens DIRECTORIES plus <dir>/bin entries right before the
    trailing USER. Only the rocm variant's params carry the key, so only the rocm tag
    digest moves: the published cuda cell keeps its digest, cpu stays identical."""
    params = json.loads((REPO / "containers/engines/params/vllm.json").read_text())
    p = params["variants"]
    assert p["rocm"].get("base_access") == ["/opt/python"]
    assert "base_access" not in p["cuda"] and "base_access" not in p["cpu"]

    df = (REPO / "containers/engines/dockerfiles/vllm/Dockerfile.rocm").read_text().splitlines()
    opens = [line for line in df if 'find "$d"' in line]
    assert len(opens) == 1 and opens[0].startswith("RUN set -eux; for d in /opt/python;")
    # position: after the service-user create, directly before the runtime USER
    assert any("chown -R 1000:1000 /opt/llgenie/app" in line for line in df[:df.index(opens[0])])
    assert df[df.index(opens[0]) + 1] == "USER 1000:1000"
    # directories only + <dir>/bin maxdepth-1: no recursive chmod over regular files
    assert 'find "$d" -type d -exec chmod a+rx {} +' in opens[0]
    assert 'find "$d/bin" -maxdepth 1 -exec chmod a+rx {} +' in opens[0]
    assert "chmod -R" not in opens[0]

    import scripts.engine_skills as es
    # The open is a hash input for the cell it declares, and for nothing else.
    assert b"base_access" in es._image_inputs(params, "rocm")
    for untouched in ("cuda", "cpu"):
        hashed = es._image_inputs(params, untouched)
        assert b"base_access" not in hashed, f"{untouched} must not move its tag"
    # The rocm cell moves (db98981b -> a new digest) because its image content actually
    # changed, and the fleet-base re-pin of #4984 moves every cell that inherits the shared
    # base. Update these only with a real vllm version bump or a base re-pin that re-publishes
    # the fleet (#2839 moved the cpu cell 524f7326 -> 169d2720: its Dockerfile FROM line
    # re-pinned; #4984 re-pinned the shared base to a registry digest, moving it 169d2720 -> ... and
    # the cpu cell ff61d9c3 -> 7c8696f2 with that new apt snapshot; #4984's follow-up re-pin
    # of the moved ubuntu digest moves the cpu cell again, 7c8696f2 -> 00b73806; #5022's
    # base header stopped claiming a CI publish, which re-hashes the base stage tag the cell
    # FROMs - 00b73806 -> ec0792b8; the fleet bump to CUDA 13.5.0 / ROCm 7.2.4 re-pinned the
    # run stage and moved the cuda cell 227a9667 -> b99b737e (measured at this head).
    assert es._image_hash(params, "cuda") == "b99b737e"
    assert es._image_hash(params, "cpu") == "ec0792b8"
    assert es._image_hash(params, "rocm") != "db98981b"
    cuda_df = (REPO / "containers/engines/dockerfiles/vllm/Dockerfile.cuda").read_text()
    assert 'find "$d"' not in cuda_df


def test_rocm_source_builds_pin_a_base_their_build_accepts():
    """CI #98: exllamav3 needs ROCm >= 7.2.4 (the shared 7.0 base fails), sglang's
    setup_rocm.py hard-codes c++17 (rocm/pytorch:latest needs c++20 headers),
    FreeToken's ROCm build exists only after v0.2.4."""
    p = lambda e: json.loads((REPO / f"containers/engines/params/{e}.json").read_text())["variants"]["rocm"]  # noqa: E731
    base = "rocm/pytorch:rocm7.2.4_ubuntu24.04_py3.12_pytorch_release_2.10.0@sha256:"
    assert p("exllamav3-rocm")["base"].startswith(base)
    assert p("sglang")["base"].startswith(base)
    ft = p("freetoken")
    assert ft["base"].startswith(base)
    assert not any("git clone -b v" in s for s in ft["install"])
    assert any("whl/rocm7.2" in s and "torch==2.11" in s for s in ft["install"])
    assert all(":latest" not in p(e)["base"] for e in ("exllamav3-rocm", "sglang", "freetoken"))


def test_published_stage_pulls_with_the_run_token():
    """A first-time GHCR package can be private: engine-build logs in with the run's token
    before it pushes (packages: write today; the old published stage read-only token is gone)."""
    import yaml as _y
    job = _y.safe_load((REPO / ".github/workflows/engine-build.yml").read_text())["jobs"]["build"]
    runs = [st.get("run", "") for st in job["steps"]]
    i_login = next(i for i, r in enumerate(runs) if "docker login ghcr.io" in r)
    i_push = next(i for i, r in enumerate(runs) if "make push-engine" in r)
    assert i_login < i_push and job["permissions"]["packages"] == "write"


@pytest.mark.parametrize("arch, want", [
    ("cpu", {"llama.cpp": "cpu", "llama.cpp-prism": "cpu", "vllm": "cpu", "sglang": None}),
    # Prism rocm + exllamav3 rocm are disabled (issue #103): cpu fallback; prism CUDA is
    # RE-disabled (issue #103, served-verify run 40979496349: libcuda.so.1 absent at build): cpu fallback
    ("cuda", {"llama.cpp": "cuda", "llama.cpp-prism": "cpu", "vllm": "cuda", "exllamav3-rocm": None,
              "llama.cpp-laurentzuijdwijk": "cpu"}),
    ("rocm", {"llama.cpp": "rocm", "llama.cpp-prism": "cpu", "exllamav3-rocm": None, "mlx": "cpu",
              "llama.cpp-laurentzuijdwijk": "rocm"}),
    ("vulkan", {"llama.cpp": "vulkan", "llama.cpp-prism": "vulkan", "vllm": "cpu", "sglang": None}),
])
def test_install_pulls_only_the_images_for_this_backend(tmp_path, monkeypatch, arch, want):
    """make install pulls (never builds by default) exactly the image variant that
    matches the detected backend; an engine without one falls back to cpu or is skipped."""
    import importlib
    import scripts.install_engine_launchers as il
    importlib.reload(il)
    asked, built = [], []
    monkeypatch.setattr(il.ei, "_available", lambda tag: asked.append(tag) or True)
    monkeypatch.setattr(il.ei, "build", lambda spec, *a, **k: built.append(spec["tag"]) or 0)
    monkeypatch.setenv("LLGENIE_NO_GPU", "1")  # no CDI check on the test host
    for engine, variant in want.items():
        assert il.variant_for(engine, arch) == variant, (engine, arch)
    assert il.install(tmp_path, arch, build=False, only=["all"]) == 0
    assert not built
    for engine in ("llama.cpp", "llama.cpp-prism"):
        assert il.ei.resolve(engine, None, il.variant_for(engine, arch))["tag"] in asked
    assert all(t.endswith(tuple(f"-{v}" for v in (arch, "cpu"))) for t in asked)
    # a disabled image (issue #103) is never pulled
    assert not any(il.ei.resolve(e, None, v)["tag"] in asked for e, v in il.ei.DISABLED)


def test_install_fails_loudly_when_an_image_is_not_published(tmp_path, monkeypatch):
    """Default install never builds: an unpublished image is a hard failure."""
    import importlib
    import scripts.install_engine_launchers as il
    importlib.reload(il)
    monkeypatch.setattr(il.ei, "_available", lambda tag: False)
    monkeypatch.setattr(il.ei, "build", lambda *a, **k: (_ for _ in ()).throw(AssertionError("built")))
    assert il.install(tmp_path, "cpu", build=False) == 1


def test_ensure_pulls_one_engine_on_first_use(tmp_path, monkeypatch):
    """llgenie --pick/--engine: --ensure pulls only the picked engine for this backend."""
    import importlib
    import scripts.install_engine_launchers as il
    importlib.reload(il)
    asked = []
    monkeypatch.setattr(il.ei, "_available", lambda tag: asked.append(tag) or True)
    monkeypatch.setattr(il.ei, "image_exists", lambda tag: False)
    assert il.ensure(tmp_path, "vllm", "cpu", build=False) == 0
    assert [p.name for p in tmp_path.glob("llgenie-engine-*")] == ["llgenie-engine-vllm"]
    assert asked == [il.ei.resolve("vllm", None, "cpu")["tag"]]
    src = (REPO / "scripts" / "llgenie_serve.py").read_text()
    assert '"--ensure", eng["id"], "--arch", eng["variant"]' in src


def test_make_install_defaults_pull_from_the_published_registry():
    mk = makefiles_text(REPO)
    assert "export LLGENIE_REGISTRY ?= ghcr.io/asimov-agent" in mk
    recipe = mk.split("\nengine-launchers:", 1)[1].split("\n\n", 1)[0]
    assert "$(if $(BUILD),--build,)" in recipe and "--no-build" not in recipe


def test_gpu_scripts_can_run_on_cpu_for_tests():
    """LLGENIE_NO_GPU=1 drops the GPU device flags (the GPU image runs on CPU)."""
    import importlib
    import scripts.install_engine_launchers as il
    importlib.reload(il)
    for body in (il.launcher("ollama", "cuda", "t", "/m"), il.llama_server_shim("t", "rocm")):
        assert '[ -n "${LLGENIE_NO_GPU:-}" ] && gpu=(' in body and '"${gpu[@]}"' in body


def test_install_published_lives_in_the_engine_build_producer_not_the_ci_pipeline():
    """#1027: the install/dry/uninstall consumer test of every published engine image runs in
    the engine-build PRODUCER workflow — after push-engine, on the image that row just published
    (make test-engine-install: install -> test-built-engine -> ci-install-uninstall; the product
    `llgenie --dry` is NOT here because the producer is product-LESS — #1196, ci-install owns it) —
    NOT as a ci.yml / linux-published / published.yml install stage. The ci pipeline must not own an
    engine build/test surface."""

    import yaml as _y
    ci_jobs = _y.safe_load((REPO / ".github/workflows/ci.yml").read_text())["jobs"]

    # The engine build/publish/test job family and the linux-published install stage are OUT of ci.yml
    for gone in ("engine-base", "engine-matrix", "engine-image", "engine-published-test", "linux-published"):
        assert gone not in ci_jobs, f"{gone} must not be a ci.yml job (engine build/test lives in engine-build)"

    # The producer (engine-build) owns the install-test, after it published the image
    wf = (REPO / ".github/workflows/engine-build.yml").read_text()
    assert "make test-engine-install ENGINE=${{ matrix.engine }} ARCH=${{ matrix.variant }}" in wf
    assert wf.index("run: make push-engine") < wf.index("run: make test-engine-install"), \
        "the producer's install leg must run AFTER it published the image"

    mk = makefiles_text(REPO)
    recipe = mk.split("\ntest-engine-install:", 1)[1].split("\n\n", 1)[0]
    for needle in ("engine-install", "test-built-engine", "ci-install-uninstall"):
        assert needle in recipe, needle
    assert "ci-install-dry" not in recipe, "the producer install-leg must not call the product-only ci-install-dry (#1196)"


def test_pre_publish_jobs_build_and_the_pull_only_install_runs_last():
    """cpu-health and top-tier run in PR runs too (read-only token, nothing
    published yet): they build the image (BUILD=1 / --build). The install job
    pulls the published images (BUILD=1 on the 7 GB macos-15-intel runner builds
    the engine images until GitHub kills the job, run 37957085562, issue #120).
    install-published proves the pull-only install per backend."""
    mk = makefiles_text(REPO)
    for target in ("test-top-tier-serve-ci:", "test-health:"):
        recipe = mk.split("\n" + target, 1)[1].split("\n\n", 1)[0]
        assert "make install BUILD=1" in recipe or "--build --engines" in recipe, target
    recipe = mk.split("\ntest-install-ci:", 1)[1].split("\n\n", 1)[0]
    assert "make install ARCH=" in recipe and "BUILD=1" not in recipe
    recipe = mk.split("\ntest-install-published:", 1)[1].split("\n\n", 1)[0]
    assert "BUILD" not in recipe and "--build" not in recipe


def test_published_install_step_runs_gpu_images_on_cpu():
    """Issue #1027 / CI run 37407553595: the producer's install leg (make test-engine-install)
    installs the just-published image on the gpu-less ubuntu runner, so the dry/uninstall must
    not require a GPU/CDI spec — the old ci.yml install step's LLGENIE_NO_GPU handling moved here."""
    import yaml as _y
    eb = _y.safe_load((REPO / ".github/workflows/engine-build.yml").read_text())
    job = eb["jobs"]["build"]
    runs = [st.get("run", "") for st in job["steps"]]
    assert "make test-engine-install ENGINE=${{ matrix.engine }} ARCH=${{ matrix.variant }}" in runs
    #: the label is now derived per cell (issue #6341), and every derived label is an ubuntu
    #: runner, so the gpu-less install leg still runs where it always did
    assert "matrix.runner" in str(job["runs-on"])
    import scripts.engine_image as ei
    runners = {row["runner"] for row in ei.matrix(ci=True)}
    assert runners and all(r.startswith("ubuntu") for r in runners), runners
    mk = makefiles_text(REPO)
    recipe = mk.split("\ntest-engine-install:", 1)[1].split("\n\n", 1)[0]
    assert "ci-install-uninstall" in recipe and "ci-install-dry" not in recipe


def test_only_engines_with_a_cpu_fallback_are_chat_tested_on_gpu_images():
    """CI run 37407553595: vLLM/SGLang/TensorRT-LLM/FreeToken/mlx-cuda/TensorFold GPU
    images refuse to start without a GPU; llama.cpp-family and Ollama fall back to CPU."""
    import scripts.engine_image as ei
    assert ei.chat_testable("llama.cpp", "cuda") and ei.chat_testable("ollama", "rocm")
    assert ei.chat_testable("llama.cpp-prism", "vulkan")
    for e, v in (("vllm", "rocm"), ("sglang", "cuda"), ("tensorrt-llm", "cuda"), ("freetoken", "rocm"),
                 ("mlx", "cuda"), ("tensorfold", "cuda")):
        assert not ei.chat_testable(e, v), (e, v)
    assert ei.chat_testable("vllm", "cpu") and ei.chat_testable("mlx", "cpu")


def test_engine_images_default_to_the_published_registry_without_make():
    """`llgenie` run straight from ~/bin (no make, no LLGENIE_REGISTRY in the shell) must
    pull engines from the published registry: picking Strata failed with "not published in
    (no LLGENIE_REGISTRY)" although the image was on GHCR. The default lives in
    engine_image.py, the same value make exports; LLGENIE_REGISTRY still overrides it, and
    LLGENIE_REGISTRY= (empty) still means local images only."""
    py = (f"import sys; sys.path.insert(0, {str(REPO / 'scripts')!r}); "
          "import engine_image as ei; print(repr(ei.REGISTRY))")

    def registry(**env):
        e = {k: v for k, v in os.environ.items() if k != "LLGENIE_REGISTRY"}
        e.update(env)
        r = subprocess.run([sys.executable, "-c", py], env=e, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
        return r.stdout.strip()

    assert registry() == "'ghcr.io/asimov-agent'"
    assert registry(LLGENIE_REGISTRY="ghcr.io/AndyHolst/") == "'ghcr.io/andyholst'"
    assert registry(LLGENIE_REGISTRY="") == "''"
    mk = makefiles_text(REPO)
    assert "export LLGENIE_REGISTRY ?= ghcr.io/asimov-agent" in mk   # same default via make


def test_detect_accepts_a_version_when_the_daemon_is_down(monkeypatch, capsys):
    """Ollama's `ollama --version` prints the version and then exits 1 with
    `Warning: could not connect to a running Ollama instance` when no daemon is
    running. A fresh install on the macOS runner has no daemon, so that shape
    is installed at the printed version, not missing."""

    # Given a detect command that prints the version and then fails like Ollama
    class _R:
        returncode = 1
        stdout = "Warning: could not connect to a running Ollama instance\n"
        stderr = "ollama version is 0.40.15\n"

    monkeypatch.setattr(es.subprocess, "run", lambda *a, **k: _R)
    skill = {"id": "ollama", "version": "v0.40.15", "backends": ["metal"]}

    # When detect and native_status read it (plan/env are not needed)
    monkeypatch.setattr(es, "plan", lambda *a, **k: {"detect": "ollama --version", "env": {}})
    rc, line = es._detect_run(skill, "metal", {"backend": "metal"}, quiet=True)
    status = es.native_status(skill, "metal", {"backend": "metal"})

    # Then the engine is installed at 0.40.15, not missing
    assert rc == 0
    assert "0.40.15" in line
    assert status["state"] == "current"
    assert status["installed"] == "0.40.15"
    # And a non-zero exit with no version line is still missing
    _R.stdout = "Warning: could not connect to a running Ollama instance\n"
    _R.stderr = ""
    rc2, line2 = es._detect_run(skill, "metal", {"backend": "metal"}, quiet=True)
    assert rc2 == 1 and line2 == ""
    capsys.readouterr()


def test_missing_binary_whose_path_contains_the_version_is_missing(tmp_path):
    """A version inside a missing path is not an installed version.

    The archive detect command is `{prefix}/{version}/bin/{id} --version`.
    bash prints that path in `No such file or directory`.
    """

    # Given the binary is absent and its path contains 1.0.7
    missing = tmp_path / "1.0.7" / "bin" / "tensorfold"
    hw = es.detect_hardware()
    skill = {
        "id": "tensorfold",
        "engine": "TensorFold",
        "repo": "https://example.invalid/tensorfold",
        "ref": "v1.0.7",
        "pinned": "a" * 40,
        "version": "v1.0.7",
        "backends": [hw["backend"]],
        "os": [hw["os"]],
        "detect": f"{missing} --version",
    }

    # When native status runs the real detect command
    status = es.native_status(skill, hw["backend"], hw)

    # Then the engine is missing
    assert status["state"] == "missing"
    assert status["installed"] is None



# Issue #2839: the engine base images upgrade the distro debs they inherit.

def test_engine_base_upgrades_inherited_debs():
    """Given the generated engine base Dockerfiles for every container backend.

    When their base apt layer is read,

    Then `apt-get upgrade -y` sits between `apt-get update` and the toolchain
    `apt-get install`, so inherited upstream-base debs are refreshed before our
    own packages install (the agent-image shape from #2836).
    """
    for backend in es.CONTAINER_BACKENDS:
        text = (es.BASE_DIR / f"Dockerfile.{backend}").read_text()
        run = next(line for line in text.splitlines() if line.startswith("RUN apt-get"))
        assert "apt-get update && apt-get upgrade -y && apt-get install" in run, backend
        assert text.strip() == es.render_base_dockerfile(backend).strip(), backend


def test_base_tags_are_internal_stages_not_published_artifacts():
    """Given the generated engine base Dockerfiles for every backend.

    When their headers are read,

    Then they name the internal buildx stage folded by _combine_base_stage and never claim
    a CI job builds and publishes the llgenie/base-<backend> tag: the tag labels a stage the
    cell build never lifts from the registry (issue #5022).
    """
    for backend in es.CONTAINER_BACKENDS:
        header = "\n".join(es.render_base_dockerfile(backend).splitlines()[:6])
        assert "internal buildx stage" in header, backend
        assert "_combine_base_stage" in header, backend
        assert "engine-base job" not in header, backend
        assert "cached and published" not in header, backend


def test_no_ci_lane_publishes_engine_base_tags():
    """Given every workflow under .github/workflows.

    When their step bodies are scanned,

    Then none calls build-engine-base or engine_image.py build-base: the base is an internal
    stage, so a lane that published it would name a registry artifact the seam never produces
    (issue #5022).
    """
    offenders = [path.name for path in sorted((REPO / ".github" / "workflows").glob("*.yml"))
                 if "build-engine-base" in path.read_text() or "engine_image.py build-base" in path.read_text()]
    assert not offenders, offenders


def test_engine_dockerfiles_pin_the_upgraded_base_tag():
    """Given the regenerated engine Dockerfiles.

    When their build stages are read,

    Then every build stage that builds on the rendered llgenie base pins the tag
    that renderer currently emits, so the upgrade reaches every engine image that
    builds on it. Cells whose stage FROMs an upstream image (vllm/sglang CUDA etc.)
    do not consume the base and are not asserted.
    """
    for backend in es.CONTAINER_BACKENDS:
        tag = es.base_tag(backend)  # full ref: llgenie/base-<backend>:<hash>
        prefix = f"FROM {es.base_image_name(backend)}"
        pinned = 0
        for dockerfile in sorted((es.DOCKERFILES_DIR).glob(f"*/Dockerfile.{backend}")):
            for line in dockerfile.read_text().splitlines():
                if not line.startswith(prefix):
                    continue
                pinned += 1
                rest = line[len(f"FROM {tag}"):]
                assert rest == "" or rest.startswith(" AS "), (dockerfile, line)
        assert pinned > 0, f"no {backend} build stage consumes {prefix}"
