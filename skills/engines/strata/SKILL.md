---
name: engine-strata
description: "Use when installing Strata (Qwen3.8-Flash-Next 125B MoE across GPU/RAM/SSD; NVIDIA r580+ or AMD RDNA) and serving it as llm-local."
engine: "Strata"
id: strata
repo: https://github.com/Niko1221/Strata
ref: v0.2.23
ref_kind: tag
version: v0.2.23
pinned: 3cc9d598dcf98b7e7efd3cc706d818c97fceb292   # held BELOW v0.2.24 on purpose: from v0.2.24 the engine's `--help` format string carries an unescaped `3%` (engine/src/program/generate.cpp:1458 at v0.2.28) and the binary dumps core on it — measured in the built image (exit 139, 18219 bytes; cuda `-h` answers, rocm neither `-h` nor `--help`), issue #5944 / upstream Niko1221/Strata#7754. The flag gate (#580) cannot pass a pin whose help crashes, so the newest release whose help answers is the pin.
verified: "2026-12-08"
license: MIT
servable: true
context_policy: derived            # scripts/context_policy.py — the trained ceiling from the
                                   # model map (#243), bounded by the KV the card can hold (#245)
kv_policy: derived                 # scripts/context_policy.py — KV type, placement and the
                                   # expert budget, from card room and host RAM (issue #245)
backends: [cuda, rocm]
os: [linux]
formats: [gguf, strata-pack]
models: ["Qwen3.8-Flash-Next 125B"]
requires:
  min_compute_cap:
    cuda: "7.5"
  gpu_targets:
    rocm: [gfx1030, gfx1100, gfx1101, gfx1200, gfx1201]
prereqs:
  common: [git, python3]
  cuda: [nvidia-smi, nvcc]
  rocm: [rocminfo, hipcc]
hw_flags:
  cuda:
    cuda_arch: "CUDA_ARCHITECTURES={cuda_arch}"
  rocm:
    gpu_targets: "GPU_TARGETS={gpu_targets}"
install:
  common:
    # Strata's own Dockerfile (v0.1.39) compiles the engine at image build time and
    # leaves the model download to the first start, so the image never runs the
    # interactive setup.sh. setup.py's cmake_build does the compile exactly as the
    # upstream Dockerfile does. The python env is a prefix install inside the image, never on a host.
    - "test -d {src}/.git || git clone -b v{version} --depth 1 {repo}.git {src}"
    - "git -C {src} fetch --depth 1 origin tag v{version} && git -C {src} checkout -q v{version}"
    - "python3 -m venv {src}/terminal/py && {src}/terminal/py/bin/pip install --no-cache-dir -r {src}/terminal/requirements.txt"
  cuda:
    - "cd {src}/terminal && CUDA_ARCHITECTURES='{cuda_arch}' py/bin/python -c 'import os,shutil,setup; nvcc,_=setup.find_nvcc(); arch=os.environ[\"CUDA_ARCHITECTURES\"]; setup.cmake_build(setup.engine_src(), setup.ROOT/\"build\",\"strata\",[\"-DSTRATA_ENABLE_CUDA=ON\",\"-DSTRATA_BUILD_TESTS=OFF\",\"-DSTRATA_Q6K_EXPERTS=ON\",\"-DCMAKE_CUDA_ARCHITECTURES=\"+arch,\"-DCMAKE_CUDA_COMPILER=\"+nvcc],None,\"build-strata.bat\"); eng=setup.ROOT/\"engine\"; eng.mkdir(exist_ok=True); shutil.copy2(setup.ROOT/\"build\"/setup.EXE, eng/setup.EXE); import json; (eng/\"BUILD.json\").write_text(json.dumps(dict(source=\"local\", version=setup.source_version(), archs=sorted(int(x) for x in arch.split(\";\")), vision=\"none\", cuda_dirs=[d for d in (\"/usr/local/cuda/bin\",\"/usr/local/cuda/lib64\") if os.path.isdir(d)], src=setup.source_hash(setup.ENGINE_SOURCES), vision_src=None), indent=1))'"
    - "cd {src}/terminal && test -f engine/BUILD.json && test -x engine/strata && cat engine/BUILD.json   # issue #6230: the cell fails the build if it never stamped its engine"
    # setup.py reuses engine/strata only when engine/BUILD.json is present, so an unstamped cell recompiles Strata on every container start and the verify stage can only report an empty probe. Failing the build is the loud version (issue #6230).
  rocm:
    - "cd {src}/terminal && GPU_TARGETS='{gpu_targets}' py/bin/python -c 'import os,shutil,setup; arch=os.environ[\"GPU_TARGETS\"].replace(\",\",\";\"); setup.cmake_build(setup.engine_src(), setup.ROOT/\"build-hip\",\"strata\",[\"-DSTRATA_ENABLE_HIP=ON\",\"-DSTRATA_ENABLE_CUDA=OFF\",\"-DSTRATA_BUILD_TESTS=OFF\",\"-DSTRATA_Q6K_EXPERTS=ON\",\"-DCMAKE_HIP_ARCHITECTURES=\"+arch],None,\"build-strata.bat\"); eng=setup.ROOT/\"engine\"; eng.mkdir(exist_ok=True); shutil.copy2(setup.ROOT/\"build-hip\"/setup.EXE, eng/setup.EXE); import json; (eng/\"BUILD.json\").write_text(json.dumps(dict(source=\"local\", backend=\"hip\", version=setup.source_version(), archs=sorted(arch.split(\";\")), vision=\"none\", src=setup.source_hash(setup.ENGINE_SOURCES), vision_src=None), indent=1))'"
    - "cd {src}/terminal && test -f engine/BUILD.json && test -x engine/strata && cat engine/BUILD.json   # issue #6230: the cell fails the build if it never stamped its engine"
    # setup.py reuses engine/strata only when engine/BUILD.json is present, so an unstamped cell recompiles Strata on every container start and the verify stage can only report an empty probe. Failing the build is the loud version (issue #6230).
binary: "{src}/terminal/engine/strata"
binary_flags: ["--version", "--help"]   # v0.2.4's CLI answers BOTH (measured in the built image: `strata --version` -> `strata 0.1.49`, rc=0), so the probe needs no policy exemption
detect: "{binary} --version"   # the engine names itself; the pin is what `make engine-bump` moved. No pipe at all, so `set -o pipefail` cannot turn the read into a 141 (issue #616). At v0.2.4 the banner still says 0.1.49 — that is the binary's truth, the tag carries the pin.
pre_launch: "cd {src}/terminal && choice=$(py/bin/python -c 'import os,sys,setup; c=setup.gguf_choice(os.path.basename(sys.argv[1])); print(\"--family %s --model %s\" % c if c else \"\")' {model}) && (test -n \"$choice\" || (echo \"[strata] $(basename {model}) is not a Strata model file (setup.py gguf_choice)\" >&2; exit 1)) && py/bin/python setup.py --setup --yes --no-start --no-browser --gguf-dir $(dirname {model}) $choice ${{LLGENIE_CONTEXT:+--context $LLGENIE_CONTEXT}} ${{LLGENIE_KV:+--kv $LLGENIE_KV}} ${{LLGENIE_KV_STREAMING:+--kv-streaming $LLGENIE_KV_STREAMING}} ${{LLGENIE_LOW_RAM:+--low-ram $LLGENIE_LOW_RAM}} ${{LLGENIE_RESIDENT_BUDGET:+--resident-budget-gib $LLGENIE_RESIDENT_BUDGET}} ${{LLGENIE_VRAM_RESERVE:+--vram-reserve-mib $LLGENIE_VRAM_RESERVE}} ${{LLGENIE_MMAP_EXPERTS:+--mmap-experts}} ${{LLGENIE_KV_RESIDENT:+--kv-resident $LLGENIE_KV_RESIDENT}} --data-dir /models/strata --port {port} --host {host}"
launch: "cd {src}/terminal && cfg=$(ls -t {src}/terminal/strata-*.json | head -1) && py/bin/python -c 'import json,sys; p,a=sys.argv[1:3]; c=json.load(open(p)); al=c.get(\"aliases\") or []; c[\"aliases\"]=al if a in al else al+[a]; json.dump(c,open(p,\"w\"),indent=1)' \"$cfg\" {alias} && py/bin/python serve/server.py --engine strata --config \"$cfg\" --api-key none --port {port} --host {host}"
health: "GET /health"
alias_mode: config
container:
  cuda:
    apt: [libatomic1, libgomp1, python3-venv, libnuma1, tini, zlib1g]
  rocm:
    base: "rocm/pytorch:rocm7.2.4_ubuntu24.04_py3.12_pytorch_release_2.10.0@sha256:4449f856653602317e4101a76fce599c7fcd58ccec2e539951fce5f73083179e"   # the shared rocm/dev 7.0 base has no HIP cmake package (CI #106)
    gpu_targets: "gfx1030;gfx1100;gfx1101;gfx1200;gfx1201"   # Strata HIP hard-fails on anything else (engine/cmake/hip_backend.cmake at the pin): gfx942 is not a Strata target (issue #3543)
    apt: [libatomic1, libgomp1, python3-venv, libnuma1, tini, zlib1g]
upstream_watch: [terminal/requirements.txt, terminal/requirements-build.txt, terminal/requirements-monitor.txt, terminal/serve/server.py, engine/CMakeLists.txt, engine/cmake/hip_backend.cmake, docs/INSTALL.md, docs/DETAILS.md]
---

# Strata

A llama.cpp-derived C++ engine plus a Python server. It serves **only Qwen3.8-Flash-Next
(125B MoE)** and streams experts across GPU, RAM and SSD. Its image is built the way
Strata's own Dockerfile builds it: the engine is compiled into the image, and the model
is downloaded on the first start.

At `v0.2.28` the repository root holds the engine's sources and the Python lives in `terminal/`:
the pinned requirements file is `terminal/requirements.txt` (there is no root `requirements.txt`
any more), `terminal/serve/server.py` is the server, `home()` - where the `strata-*.json` run configs
are written - is `terminal/`, and the compiled engine lands in `terminal/engine/strata`. Both install
commands therefore `cd {src}/terminal` and compile from `engine_src()` (`../engine`), which is where
`cmake_build` expects the `CMakeLists.txt`. Strata vendors its ggml tree in `third_party/strata-ggml`,
so the cuda/rocm commands must NOT pass `-DSTRATA_GGML_DIR`: the literal `None` lands on cmake as
`src/None/ggml` and `cmake/strata_ggml.cmake`'s `add_subdirectory` fails (the v0.2.15 bump's cuda/rocm
red, issue #2868). The engine build keeps the defines the pinned `setup.py` passes
(`STRATA_ENABLE_CUDA`/`STRATA_ENABLE_HIP`, `STRATA_BUILD_TESTS=OFF`, `STRATA_Q6K_EXPERTS=ON`, the arch
list, the `engine/BUILD.json` stamp). For AMD, the pinned `engine/cmake/hip_backend.cmake` reads
`CMAKE_HIP_ARCHITECTURES` and never reads `GPU_TARGETS`, and it `FATAL_ERROR`s on any gfx outside its
validated/community/unvalidated sets - `gfx942` is not one of them (issue #3543).

**Pin hold.** The daily bump wants to move this skill to `v0.2.28`, but every release from
`v0.2.24` prints its usage with a malformed format string and SIGSEGVs on `--help`/`-h`
(measured in the cuda and rocm image tests, runs 47518022959 and 47518057860; the offending line is
still `3%` at `engine/src/program/generate.cpp:1458` on the `v0.2.28` tag, read 2026-12-08; filed as
issue #5944, upstream Niko1221/Strata#7754). An image whose binary cannot answer its flags fails
`make check-engine-skill-flags` and the build lane's image test, so the pin stays at `v0.2.23` — the
newest release that answers them. `tests/test_engine_pins_hold.py` locks the hold.

## Hardware parameters

- **cuda:** NVIDIA RTX 20-50 with >= 12 GB, driver r580+ / CUDA 13. The image compiles
  the engine for the fat CUDA arch list (`CUDA_ARCHITECTURES={cuda_arch}`), exactly as
  the upstream Dockerfile does, so one image covers RTX 20/30/40/50.
- **rocm:** RX 6800/6900 (gfx1030), 7900 XT/XTX (gfx1100), 7800/7700 (gfx1101),
  9060 XT (gfx1200), 9070 (gfx1201), R9700. The engine is compiled for the card.
- **RAM/SSD tiers, every residency flag derived (issue #5931):** `--resident-budget-gib` is
  the host RAM left for the expert arena after the cache the launch already claimed, minus a
  4 GiB headroom for the OS, the Python server and the streaming buffers; `--mmap-experts`
  is set by the same weights-vs-RAM rule that makes `--low-ram` `mmap`; `--vram-reserve-mib`
  is the engine's own 700 MiB automatic reserve plus the MiB of cache placed on the card; and
  `--kv-resident N` keeps N cells of each layer in VRAM while the rest streams, capped by half
  the card room and never below the engine's 20480-cell floor — when the room cannot hold
  that many cells, llgenie emits no flag at all. None of these are baked numbers: they reach
  the engine through the same `:+` indirection as `--context` and `--kv`. llgenie passes the
  flag, never the engine's `LLAMA_RESIDENT_BUDGET_GB`, so the budget is authored once.
  `make check-engine-skill-flags` is the gate that keeps the two lists from drifting (issue #242).
- **Context and cache, derived from the card and the host RAM (issues #243, #245, #247):**
  the launch carries `${LLGENIE_CONTEXT:+--context $LLGENIE_CONTEXT}`,
  `${LLGENIE_KV:+--kv $LLGENIE_KV}` over the engine's accepted types
  `--kv q4_0|int8|k8v4`, `${LLGENIE_KV_STREAMING:+--kv-streaming $LLGENIE_KV_STREAMING}`
  and `${LLGENIE_LOW_RAM:+--low-ram $LLGENIE_LOW_RAM}` — llgenie exports those four from the
  hardware in front of the launch, never baked into the frozen params, because the same image
  runs on a 24 GiB and a 16 GiB card. The cache arithmetic is the engine's own fit table —
  `UD_FIT_KV_BYTES` = 2112 fp16 / 1056 int8 / 576 q4_0 / 816 k8v4 bytes per token per attention
  layer, 13 layers at the pin — read in `scripts/context_policy.py`, never invented here.
- Disk: about 80 GB (model) + 6 GB (MTP layer). Use an NVMe SSD.
- **Context window:** the map records each family's trained window in `context` and the ladder the
  engine offers in `context_options` (at v0.2.15: 262144 trained, `[8192, 32768, 65536, 131072,
  204800, 262144, 393216, 524288]`), both derived from the pinned `setup.py` by
  `make sync-strata-models` and verified hermetically by `make check-strata-models` (#243). Ask
  `model_engine_pick.strata_context(family)` instead of reading it off this file.

## Serving as llm-local

`serve/server.py --config <strata-*.json> --host 127.0.0.1 --port 11434`. server.py has no alias
flag: the launch adds `llm-local` to the config's `aliases` (Strata #297), so `/v1/models` lists it
and replies carry it. The server answers any model name either way.
Routes: `/v1/chat/completions`, `/v1/messages`, `/v1/responses`, `/v1/models`, `/health`.
At v0.2.15 the server requires an API key on `/v1/*` by default (`--api-key` / `$STRATA_API_KEY`);
`launch` passes `--api-key none` (the server's explicit
key-free choice: it also overrides a stray `$STRATA_API_KEY`) because llgenie serves inside the host's local network boundary,
like an unauthenticated `llama-server` — the server warns once and never refuses.

## Model files (llgenie)

Strata runs only the GGUF files its `setup.py` names (`MODELS` / `FAMILIES` / `HF_REVISIONS`).
`data/strata_models.json` is that table at the pinned commit (`make sync-strata-models`;
`make check-strata-models` fails on drift). llgenie downloads every shard of the choice
`setup.py --yes` makes on the host (`qwen` `IQ3_XXS` from 60 GB of RAM, else `qwen` `Q2_0`) from
its repo at its pinned revision, and `pre_launch` passes `--family` / `--model` from Strata's own
`gguf_choice(<first shard>)`, so setup never picks another size inside the container.
