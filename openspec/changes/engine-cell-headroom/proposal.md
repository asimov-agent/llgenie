## Why

The `engine-build-tensorrt-llm-cuda` producer cell dies with the runner itself running out of disk: run 47674347951 (job 146160647846, 20m 26s) ends with `System.IO.IOException: No space left on device : '/home/runner/actions-runner/cached/2.338.2/_diag/Worker_20261206-163940-utc.log'` — the Actions worker could not write its own diagnostic log, and `--log-failed` returns an empty body (the log blob 404s). The same cell failed identically at run 47665401718. The headroom step gates every cell against one flat number (`LLGENIE_DISK_FLOOR_GB: "30"`) and runs on `ubuntu-latest` regardless of what the cell pulls, so an oversized prebuilt base is neither placed on a runner that can hold it nor reported as a capacity failure — it just vanishes into an empty failed log while blocking every fleet bump (issue #1633, producer must build before merge).

## What Changes

- The disk floor is derived per cell from the cell's committed base image: a base that ships a multi-GB baked tree gets a 60 GiB floor, a cell that builds from a small base keeps 30 GiB. `scripts/engine_cell_headroom.py` owns the derivation and `make engine-headroom-report` / `make check-engine-headroom` expose it.
- Each matrix cell carries the runner label it should run on. A larger runner is used only when the org has provisioned one (the matrix job probes `orgs/<owner>/actions/runners`); the lane never places a cell on a label it has not proven exists. Larger hosted runners are billed per minute even in public repositories (GitHub's runner-pricing page), so the free lever is not the runner - it is what the build writes to disk.
- A local build of a cell whose base image ships a multi-GB baked tree is routed to the `docker` driver, so the build goes straight into the daemon instead of paying the container driver's export+load copy (~3x the image; measured 16.40 GiB compressed / 83 layers for `nvcr.io/nvidia/tensorrt-llm/release:1.3.0`, 29.14 GiB / 33 layers for `docker.io/rocm/vllm:rocm10.1.0_...`). A pushed build streams to the registry and keeps the cache-capable driver.
- A build step that dies from capacity now prints an explicit capacity finding — the `df` line and the free-space number — into the job output instead of leaving an unreadable empty log.

## Impact

- Affected specs: `engine-build` (new requirement `per-cell-build-headroom`).
- Affected files: `scripts/engine_cell_headroom.py` (new), `scripts/engine_image.py`, `mk/engines.mk`, `.github/workflows/engine-build.yml`, `tests/test_engine_build_workflow.py`, `tests/test_engine_cell_headroom.py` (new), `scripts/package-layers.json`.
