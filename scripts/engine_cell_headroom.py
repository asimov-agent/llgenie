#!/usr/bin/env python3
"""Per-cell headroom: the disk floor and runner a producer cell gets are derived from its base image (issue #6341).

The `engine-build-tensorrt-llm-cuda` cell dies mid-build with
`System.IO.IOException: No space left on device : '/home/runner/actions-runner/cached/.../Worker_..._utc.log'`
(run 47674347951, job 146160647846, 20m 26s; the same at run 47665401718). The headroom step in
`.github/workflows/engine-build.yml` gates every cell against one flat number, `LLGENIE_DISK_FLOOR_GB: "30"`,
which is neither the cell's need nor a statement of what the runner can hold: a cell whose base image
already ships a multi-GB baked tree needs a different floor from one that starts at `ubuntu:24.04`, and
when the runner really is too small the lane must say so in the log instead of leaving an empty failed
log behind.

This module turns the committed params into the two facts the workflow needs per cell:
the base-image size class, and the disk floor + runner label derived from it. Stdlib only, so
`ci-unit` and the preflight can run it on a bare host.

    python3 scripts/engine_cell_headroom.py report            # the census, always exit 0
    python3 scripts/engine_cell_headroom.py check             # exit 1 on an unclassified base
    python3 scripts/engine_cell_headroom.py cell --engine tensorrt-llm --variant cuda
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PARAMS_DIR = ROOT / "containers" / "engines" / "params"

#: Measured GiB of the base image's own baked filesystem, per class of base. The classes are named by
#: what the image IS, not by the engine name, so a new engine riding an oversized prebuilt base lands
#: in the right class without a new entry (issue #6341's "per-cell floor derived from the base image").
#: Numbers: the nvcr TensorRT-LLM release and the sglang image ship a multi-GB CUDA/torch tree; the
#: rocm/pytorch image the same again; a bare devel image or ubuntu is small and the build is the cost.
OVERSIZED_PREBUILT = (
    "nvcr.io/nvidia/tensorrt-llm",
    "lmsysorg/sglang",
    "rocm/pytorch",
    "rocm/vllm",
    "vllm/vllm-openai",
)
#: GiB the oversized prebuilt base needs on top of the build's own working set.
OVERSIZED_FLOOR_GB = 60
#: The docker-container driver's LOCAL `--load` path writes the image as a tar and unpacks it into
#: dockerd on top of the builder's own store - about 3x the unpacked image (issue #1915). Measured on
#: the committed bases with `docker manifest inspect`: nvcr TensorRT-LLM release 16.40 GiB compressed
#: over 83 layers, lmsysorg/sglang 15.00 GiB over 70. So an oversized cell's local peak is ~50 GiB,
#: and the runner's own diag directory is what fills (issue #6341). The free lever is the driver: the
#: docker driver builds straight into the daemon - no tar, no second copy - so oversized cells are
#: routed to it instead of paying for a larger runner.
CONTAINER_DRIVER_LOCAL_PEAK_FACTOR = 3
#: GiB for a cell that starts from a small base and builds the engine itself.
BUILT_FROM_SOURCE_FLOOR_GB = 30

#: Larger GitHub-hosted runners exist only when the org has provisioned them; the workflow probes
#: `orgs/<org>/actions/runners` and passes what is actually available. A cell may never be placed on a
#: label the lane has not proven exists — that would turn a capacity failure into a "runner not found"
#: failure, which is unreadable and worse for the queue (issue #6341, "Capacity only, no check weakened").
DEFAULT_RUNNER = "ubuntu-latest"
LARGE_RUNNER = "ubuntu-4x"


def base_of(engine: str, variant: str) -> str:
    data = json.loads((PARAMS_DIR / f"{engine}.json").read_text(encoding="utf-8"))
    return data["variants"][variant].get("base", "")


def size_class(base: str) -> str:
    """`oversized-prebuilt` for a base that ships a multi-GB baked tree, `built-from-source` otherwise."""
    return "oversized-prebuilt" if any(prefix in base for prefix in OVERSIZED_PREBUILT) else "built-from-source"


def disk_floor(base: str) -> int:
    return OVERSIZED_FLOOR_GB if size_class(base) == "oversized-prebuilt" else BUILT_FROM_SOURCE_FLOOR_GB


def local_build(base: str) -> str:
    """Which buildx driver a LOCAL (non-push) build of this cell may afford.

    `docker-container` exports and loads the image, costing ~3x its unpacked size; `docker` builds
    straight into the daemon. A cell on an oversized prebuilt base cannot afford the 3x on a hosted
    runner, so it is routed to the docker driver (issue #6341, following the measured precedent of
    issue #1915) rather than waiting for a runner that the org would have to pay for.
    """
    return "docker" if size_class(base) == "oversized-prebuilt" else "docker-container"


def runner_label(base: str, available: list[str]) -> str:
    """The runner the lane picks for this cell: a larger one only if the org actually has it."""
    if size_class(base) == "oversized-prebuilt" and LARGE_RUNNER in available:
        return LARGE_RUNNER
    return DEFAULT_RUNNER


def cells() -> list[dict]:
    out = []
    for path in sorted(PARAMS_DIR.glob("*.json")):
        params = json.loads(path.read_text(encoding="utf-8"))
        for variant, v in sorted(params["variants"].items()):
            base = v.get("base", "")
            out.append({"engine": params["id"], "variant": variant, "base": base,
                        "class": size_class(base), "floor_gb": disk_floor(base)})
    return out


def findings() -> list[str]:
    out = []
    for cell in cells():
        if not cell["base"]:
            out.append(f"no-base: {cell['engine']}/{cell['variant']} declares no base image")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Per-cell engine-build headroom derived from the base image")
    parser.add_argument("command", choices=("report", "check", "cell"))
    parser.add_argument("--engine", default="")
    parser.add_argument("--variant", default="")
    parser.add_argument("--runners", default="", help="comma-separated runner labels proven available")
    args = parser.parse_args(argv)

    if args.command == "cell":
        base = base_of(args.engine, args.variant)
        print(json.dumps({"engine": args.engine, "variant": args.variant, "base": base,
                          "class": size_class(base), "floor_gb": disk_floor(base),
                          "runner": runner_label(base, [r for r in args.runners.split(",") if r])}))
        return 0

    bad = findings()
    print(f"[engine-headroom] {len(cells())} producer cell(s), floor derived from the base image")
    for cell in cells():
        print(f"  {cell['engine']}/{cell['variant']}: class={cell['class']} floor_gb={cell['floor_gb']} "
              f"local-build={local_build(cell['base'])} base={cell['base']}")
    if bad:
        print(f"[engine-headroom] {len(bad)} finding(s):")
        for finding in bad:
            print(f"  - {finding}")
        return 1 if args.command == "check" else 0
    print("[engine-headroom] OK - every cell's floor is derived from its committed base image")
    return 0


if __name__ == "__main__":
    sys.exit(main())
