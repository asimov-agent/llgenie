# Strata's skill is written against a layout the pin no longer has

## Why

Issue #3543: the strata engine-build step dies with

```
ERROR: Could not open requirements file: [Errno 2] No such file or directory:
'/opt/llgenie/engines/strata/src/requirements.txt'
```

(job 142555327456, step #10). At `v0.2.23` and later the upstream repository moved the Python
side into `terminal/`: there is no root `requirements.txt`, the server is
`terminal/serve/server.py`, the run configs are written by `home()` into `terminal/`, and the
compiled engine lands in `terminal/engine/strata`. The skill still installs, builds and launches
from the pre-0.2.16 root layout, so every strata image build fails on the pip step. Two further
defects measured on the same lane:

- the rocm install passes `-DGPU_TARGETS=`, which `engine/cmake/hip_backend.cmake` never reads;
  the arch must reach CMake as `CMAKE_HIP_ARCHITECTURES`;
- the shared fat list `FAT_GPU_TARGETS` contains `gfx942`, and Strata's HIP CMake
  `message(FATAL_ERROR ...)` on any gfx outside its validated/community/unvalidated sets, so the
  strata image must override the target list rather than inherit it.

While re-vendoring the pin for the map, a third defect surfaced: `make check-strata-models` reds
with `ModuleNotFoundError: No module named 'download_source'`. The pinned `terminal/setup.py`
does `sys.path.insert(0, ROOT/"tools")` and imports `download_source`, and `sync`'s vendor loop
converged on its first probe because the checkout's own `tools/` was still on `sys.path` - the
vendor never received the module, and the fresh-process hermetic check then failed. That is the
same "a check that proves nothing because it imports from somewhere else" class as #519.

## What Changes

- Re-pin strata to `v0.2.28` / `ea6895db0092dc6fbc6c08c2b8fe5e8cab3fee30` (what
  `make engine-bump-plan ENGINE=strata` reports as latest) and rewrite the skill's install,
  binary, pre_launch and launch steps for the `terminal/` layout.
- Pass the AMD architecture through `-DCMAKE_HIP_ARCHITECTURES=` and give strata its own
  `container.rocm.gpu_targets`, dropping `gfx942`.
- Vendor the import surface a pinned setup.py actually needs: `_copy_module` searches the
  source's `tools/` directory as well, and the vendor probe runs with the checkout's roots
  removed from `sys.path` and its modules purged, so the vendor is proven standalone.
- Allowlist the vendored arithmetic constant (`*_TOKEN = <int> / 1e9`) in `.gitleaks.toml`,
  path-scoped to `data/vendor/strata/` (issue #3530).

## Not covered

- The cuda/rocm engine-build cells going green: image build and publish belong to CI
  (#3066, #1633).
