---
type: tooling
date: 2026-12-07
issue: 6341
pr: 6350
status: reviewed
---

# Per-cell headroom for the engine producers (#6341, PR #6350)

**Verified against** `openspec/changes/engine-cell-headroom/specs/engine-build/spec.md`.

## What was measured

`engine-build-tensorrt-llm-cuda` died mid-build with
`System.IO.IOException: No space left on device : '/home/runner/actions-runner/cached/2.338.2/_diag/Worker_20261206-163940-utc.log'`
(run 47674347951, job 146160647846, 20m 26s). Run 47665401718 failed the same way. `gh run view --log-failed`
returned no usable body and the job log blob 404'd with `BlobNotFound`, so the only thing a reader could
see was "failure". The cell pulls `nvcr.io/nvidia/tensorrt-llm/release:1.3.0`, and the headroom step
gated every cell against one flat `LLGENIE_DISK_FLOOR_GB: "30"` — the same number the #1893 note already
recorded as wrong for the oversized cells. `gh api orgs/asimov-agent/actions/runners` reports
`total_count: 0`: there is no self-hosted runner, so per-cell runner selection is the only lever.

## Decision

Each producer cell derives its own floor from the base image it declares. Bases that ship a multi-GB
CUDA tree baked in — `nvcr.io/nvidia/tensorrt-llm`, `lmsysorg/sglang`, `vllm/vllm-openai`,
`rocm/vllm`, `rocm/pytorch` — are `oversized-prebuilt` at 60 GiB; a cell built from a small devel base
keeps 30 GiB. A cell with no declared base has no derivable floor and reddens the gate, rather than
defaulting to a number nobody measured.

The matrix carries `floor_gb` and `runner` per row. The runner label is chosen only from the labels the
lane has actually observed in `orgs/<owner>/actions/runners`, so an org that has not provisioned a larger
runner never gets a row pinned to a label that does not exist — today that probe comes back empty and
every row stays on `ubuntu-latest`, with the floor raised instead.

A larger hosted runner is not the lever: GitHub's runner-pricing page states usage in public
repositories is billed at the per-minute rate, so a `ubuntu-4x` would cost the org money for every
producer run. The free lever is the local build footprint, measured on this host with
`docker manifest inspect -v`: `nvcr.io/nvidia/tensorrt-llm/release:1.3.0` is 16.40 GiB compressed over
83 layers, `docker.io/rocm/vllm:rocm10.1.0_ubuntu24.04_py3.14-pytorch_2.13.0_vllm-0.29.0` 29.14 GiB over
33, `lmsysorg/sglang:v0.5.23` 15.00 GiB over 70, `docker.io/vllm/vllm-openai:v0.34.0` 10.52 GiB over 40
and `rocm/pytorch:rocm7.2.4_...` 9.68 GiB over 8. The `docker-container` driver's local `--load` path
needs about 3x that on top of the builder's own store, which is what fills the runner. So every
oversized cell's LOCAL build is routed to the `docker` driver (the same remedy that fixed
freetoken/rocm in issue #1915), while a pushed build - which streams layers to the registry and never
pays the copy - keeps the cache-capable driver.

The build step tees its output to `build.log`, and a `failure()` step greps it for
`no space left on device` and prints `free_gb`, `floor_gb` and the runner as an explicit capacity
finding, so a capacity wedge is legible instead of an empty log.

## Status

`make engine-headroom-report` (33 cells, floors and drivers derived) and `make check-engine-headroom`
both rc=0 at the branch head; `pytest tests/test_engine_cell_headroom.py tests/test_engine_build_workflow.py
tests/test_engine_force_rebuild.py` 65 passed; `make check-workflows`, `make check-wiring`, `make lint`
green. The runner probe cannot reach a provisioned larger runner because the org has none and the
pricing makes it a paid decision - that stays with the filed side issue.

Related: [[2026-11-07-engine-build-disk-headroom]], [[2026-10-17-card-aware-engine-rank]], [[2026-12-06-fleet-sop-6212]].
