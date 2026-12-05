# Strata's skill rewritten for the terminal/ layout its pin actually has (issue #3543)

## What was verified against the spec (`openspec/changes/strata-terminal-layout/`)

- **The pin is held at `v0.2.23`, not the newest release.** `make -s engine-bump-plan ENGINE=strata`
  reports `v0.2.28` / `ea6895db0092dc6fbc6c08c2b8fe5e8cab3fee30` as latest, but the built images
  red on the flag gate: cuda run 47518022959 and rocm run 47518057860 both report
  `--help: NO ANSWER (exit 139)` (18,219 bytes of help printed, then `timeout: the monitored
  command dumped core`), and rocm answers neither `-h` nor `--help`. `--version` answers in both
  cells, so this is not a device problem and the `DEVICE_ONLY` exemption would be a lie. Upstream
  Niko1221/Strata#7754 (open) names the cause: an unescaped `3%` in the `--deterministic` help
  string, `engine/src/program/generate.cpp:1458` at v0.2.28 (present verbatim; absent at v0.2.23).
  The newest release whose help answers is therefore the pin, and
  `tests/test_engine_skills.py::test_strata_pin_is_held_below_the_release_whose_help_crashes`
  locks it (issue #5944).
- **The strata fixtures read the layout too.** `tests/test_strata_download.py`'s `strata_python`
  fixture read a root `requirements.txt` (404 at both tags) and wrote its run config beside the
  source root; both now follow `terminal/`.
- **The layout follows the pin.** At the pinned tag the repository root
  carries the engine sources and the Python lives in `terminal/`: there is no root
  `requirements.txt` (the pip step in the image failed on exactly that path, CI job
  142555327456 step #10), the server is `terminal/serve/server.py`, `home()` - where the
  `strata-*.json` run configs are written - is `terminal/`, and `cmake_build` drops the binary in
  `terminal/engine/strata`. The skill's install/common, install/cuda, install/rocm, `binary`,
  `pre_launch` and `launch` lines were rewritten accordingly, and `upstream_watch` now names the
  files the pin actually has.
- **AMD arch reaches CMake through the flag the pin reads.** `engine/cmake/hip_backend.cmake` at
  the pin defaults `CMAKE_HIP_ARCHITECTURES` to `gfx1100`, normalises `;`/spaces, and
  `message(FATAL_ERROR ...)` on any gfx outside its validated/community/unvalidated sets. It never
  reads `GPU_TARGETS`, so the rocm install step passes the detected targets into the environment
  and the CMake define `-DCMAKE_HIP_ARCHITECTURES=` instead of the dead `-DGPU_TARGETS=`.
- **`gfx942` is dropped for strata only.** `scripts/engine_skills.py`'s shared
  `FAT_GPU_TARGETS` contains `gfx942` and `_arch_variants()` falls back to it when a backend has
  no override, so the skill supplies `container.rocm.gpu_targets: "gfx1030;gfx1100;gfx1101;gfx1200;gfx1201"`
  rather than changing the shared list other engines may need.
- **The compile defines match the pin.** `-DSTRATA_ENABLE_CUDA=ON` / `-DSTRATA_ENABLE_HIP=ON`,
  `-DSTRATA_BUILD_TESTS=OFF`, `-DSTRATA_Q6K_EXPERTS=ON` (the Q6_K grouped-expert kernels upstream
  defaults ON), and no `-DSTRATA_PORTABLE=ON`: at the pin `STRATA_PORTABLE` defaults OFF and
  `STRATA_ISA_FLOOR` + `STRATA_PORTABLE` is an explicit `FATAL_ERROR`.
- **A vendored sibling that lives in `tools/` is now really vendored.** The pinned
  `terminal/setup.py` does `sys.path.insert(0, ROOT / "tools")` and `import download_source`.
  `sync`'s vendor loop converged on its first probe because the checkout's `tools/` was still on
  `sys.path` after the map read, so the vendor never received the module and the fresh-process
  hermetic check reds with `ModuleNotFoundError: No module named 'download_source'`. `scripts/strata_models.py`
  now searches `root/tools/` in `_copy_module` and, before each vendor probe, removes every
  `sys.path` entry under the resolved source roots and purges the modules imported from there.
- **The gitleaks finding is a unit conversion.** In `data/vendor/strata/strata_control/inkling_fit.py`
  line 60 the per-token gigabyte figure is computed by dividing a byte constant by `1e9`; the
  generic-api-key rule reads that `*_TOKEN = <value>` assignment shape as a key. `.gitleaks.toml`
  carries a path-scoped allowlist for `data/vendor/strata/` plus the exact arithmetic regex
  (issue #3530).

## Measured gates

- `make -s sync-strata-models` rc=0, then `make -s check-strata-models` rc=0 ("matches Strata's
  setup.py at the pinned commit"); the vendor now contains `download_source.py`.
- `make -s generate-engine-params ENGINE=strata` rc=0 (4 files changed); the generated
  `Dockerfile.rocm` carries `ENV LLGENIE_GPU_TARGETS=gfx1030;gfx1100;gfx1101;gfx1200;gfx1201`.
- `make -s check-engine-skill-flags` rc=0: "22 documented flags, every one emitted or marked operator-only".
- `pytest tests/test_engine_skills.py tests/test_strata_terminal_setup.py -k "strata or sibling"` rc=0, 8 passed.

## Decisions

- **The hold beats the bump.** `v0.2.28` is newer, but a pin whose documented flags crash cannot
  pass `make check-engine-skill-flags` (#580, #625), and exempting strata in `DEVICE_ONLY` would be
  a false reason - the crash is a format-string bug in the help text, not a device initialisation
  failure. The pin is the newest release that answers, and the engine-bump lane moves it forward
  the moment upstream #7754 is fixed.
- The engine-build cells are not covered here: image build and publish belong to CI (#3066, #1633),
  and the acceptance criterion that starts a strata server needs a human (issue #5932).
