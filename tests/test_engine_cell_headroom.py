"""Per-cell headroom: the disk floor and the runner come from the base image the cell pulls (issue #6341).

The `engine-build-tensorrt-llm-cuda` cell exhausted the runner's disk mid-build (run 47674347951,
job 146160647846: `No space left on device : '/home/runner/actions-runner/cached/.../Worker_..._utc.log'`)
while the headroom step gated every cell against one flat 30 GiB. These tests prove the floor is now
derived per cell, the runner label is only ever a label the lane has observed, and the workflow carries
a step that names an ENOSPC as a capacity finding.
"""
from __future__ import annotations

import pathlib

from scripts.engine_cell_headroom import (
    BUILT_FROM_SOURCE_FLOOR_GB,
    OVERSIZED_FLOOR_GB,
    cells,
    disk_floor,
    findings,
    local_build,
    runner_label,
    size_class,
)

WORKFLOW = pathlib.Path(".github/workflows/engine-build.yml").read_text(encoding="utf-8")


def test_an_oversized_prebuilt_base_gets_the_oversized_floor() -> None:
    # Given: the cell whose base ships a multi-GB baked CUDA tree
    base = "nvcr.io/nvidia/tensorrt-llm/release:1.3.0"
    # When: its headroom is derived
    # Then: it is the oversized class with the oversized floor
    assert size_class(base) == "oversized-prebuilt"
    assert disk_floor(base) == OVERSIZED_FLOOR_GB


def test_a_cell_built_from_a_small_base_keeps_the_source_floor() -> None:
    # Given: a cell that starts from a bare devel image and builds the engine itself
    base = "nvidia/cuda:13.0.2-devel-ubuntu24.04"
    # When: its headroom is derived
    # Then: it keeps the built-from-source floor
    assert size_class(base) == "built-from-source"
    assert disk_floor(base) == BUILT_FROM_SOURCE_FLOOR_GB


def test_sglang_is_oversized_like_the_measured_failure() -> None:
    # Given: the base the #1893 note names as the measured exhaustion
    # When: its class is derived
    # Then: it is oversized, so it is not gated by the old flat 30
    assert disk_floor("lmsysorg/sglang:v0.5.23") == OVERSIZED_FLOOR_GB


def test_no_cell_is_placed_on_a_runner_the_lane_has_not_seen() -> None:
    # Given: an oversized cell, and no larger runner provisioned
    base = "nvcr.io/nvidia/tensorrt-llm/release:1.3.0"
    # When: the runner label is chosen with an empty observed runner list
    # Then: the label is ubuntu-latest — the lane never invents one
    assert runner_label(base, []) == "ubuntu-latest"
    # And when the org does have a larger runner, the oversized cell uses it
    assert runner_label(base, ["ubuntu-latest", "ubuntu-4x"]) == "ubuntu-4x"
    # And a small cell never takes the large runner
    assert runner_label("ubuntu:24.04", ["ubuntu-4x"]) == "ubuntu-latest"


def test_every_committed_cell_has_a_derived_floor() -> None:
    # Given: every engine x variant in the committed params
    # When: the census is derived
    # Then: every cell carries a floor, and the tensorrt-llm/cuda cell is the oversized one
    rows = cells()
    assert rows and all(r["floor_gb"] > 0 for r in rows)
    cell = next(r for r in rows if r["engine"] == "tensorrt-llm" and r["variant"] == "cuda")
    assert cell["base"].startswith("nvcr.io/nvidia/tensorrt-llm")
    assert cell["floor_gb"] == OVERSIZED_FLOOR_GB
    assert findings() == []


def test_the_workflow_gates_each_cell_on_its_own_floor_not_a_flat_number() -> None:
    # Given: the build job's disk-headroom step
    step = WORKFLOW.split("name: Disk headroom", 1)[1].split("- uses:", 1)[0]
    # When: its floor is read
    # Then: it is the per-cell matrix value, not one shared literal
    assert "matrix.floor_gb" in step
    assert 'LLGENIE_DISK_FLOOR_GB: "30"' not in step


def test_the_build_job_runs_on_the_runner_the_matrix_derived() -> None:
    # Given: the build job
    job = WORKFLOW.split("  build:", 1)[1]
    # When: its placement is read
    # Then: the runner comes from the cell, and the probe that feeds it only reports observed labels
    assert "runs-on: ${{ matrix.runner }}" in job
    assert "actions/runners" in WORKFLOW


def test_an_enospc_is_reported_as_a_capacity_finding() -> None:
    # Given: the build job's steps
    # When: the failure-side capacity step is read
    # Then: it names the free-space measurement and the cell's floor, so an empty log is no longer the
    # only evidence of a capacity failure
    step = WORKFLOW.split("Capacity finding", 1)[1].split("- name:", 1)[0]
    assert "no space left on device" in step
    assert "free_gb" in step and "floor_gb" in step
    assert "issue #6341" in step


def test_an_oversized_base_builds_local_without_the_export_load_copy() -> None:
    """The free lever for a cell that cannot fit the runner is the driver, not a bigger runner.

    Given: the cell whose base ships a multi-GB baked CUDA tree (issue #6341)
    When:  its LOCAL build route is derived
    Then:  it is routed to the docker driver, which builds straight into the daemon and never writes
           the image tar that the container driver's export+load path needs (issue #1915).
    """
    # base = the tensorrt-llm cell's committed base
    assert local_build("nvcr.io/nvidia/tensorrt-llm/release:1.3.0") == "docker"
    assert local_build("docker.io/rocm/vllm:rocm10.1.0_ubuntu24.04_py3.14-pytorch_2.13.0_vllm-0.29.0") == "docker"
    # When:  a cell that builds the engine from a small base
    # Then:  it keeps the cache-capable container driver
    assert local_build("nvidia/cuda:13.0.2-devel-ubuntu24.04") == "docker-container"
    assert local_build("ubuntu:24.04") == "docker-container"


def test_the_committed_oversized_cells_reach_the_docker_driver() -> None:
    # Given: every producer cell the lane can dispatch
    rows = cells()
    # When:  the driver each cell would build on is derived from its base
    # Then:  no oversized cell is left on the export+load path
    for row in rows:
        if size_class(row["base"]) == "oversized-prebuilt":
            assert local_build(row["base"]) == "docker", (row["engine"], row["variant"], row["base"])


def test_a_publish_build_stays_on_the_cache_capable_driver(monkeypatch, tmp_path) -> None:
    """Only the local build pays the export+load; a pushed build streams to the registry.

    Given: the tensorrt-llm/cuda cell and a recorder instead of docker
    When:  it builds twice, once locally and once with push
    Then:  the local build is on the docker driver and the pushed build is not
    """
    import scripts.engine_image as ei

    seen = []

    def _capture(tag, ctx, push, cache_ref, force=False, no_cache_export=False):  # noqa: A002
        seen.append((push, no_cache_export))
        return 0

    monkeypatch.setattr(ei, "_available", lambda tag: False)
    monkeypatch.setattr(ei, "_buildx", _capture)
    monkeypatch.setattr(ei, "build_base", lambda backend, force=False, push=False: 0)

    spec = ei.resolve("tensorrt-llm", None, "cuda")
    assert ei.build(spec, force=True, push=False) == 0
    assert ei.build(spec, force=True, push=True) == 0
    assert seen == [(False, True), (True, False)], seen
