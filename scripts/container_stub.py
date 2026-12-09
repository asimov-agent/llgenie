#!/usr/bin/env python3
"""The ONE stub container runtime for the unit tier (issue #6568).

The hermetic unit suite runs in `llgenie/test` on a runner with no built engine image and no GPU,
so every test that exercises launch code has to stand in for the daemon. Six modules wrote their
own stand-in: `tests/test_security_scan.py` emits a `docker` script driven by `DOCKER_STUB_*`,
`tests/test_engine_dies_with_parent.py` intercepts argv, `tests/test_check_engine_launchers.py`
sets `engine_image.RUNTIME = "docker"` and patches the call. Six stubs mean six ways for a unit
test to quietly reach a real daemon, and no gate that could tell the two apart.

This module is the seam. A test writes the stub binary into a temp directory, puts that directory
first on PATH, and the product code path is unchanged: `scripts/engine_image.py`,
`scripts/scanner_image.py` and `scripts/security_scan.py` all resolve `RUNTIME` and exec it. The
stub records every argv it receives in a JSONL log the test reads back, and answers per verb from
the manifest the test supplies.

    bin, log = stub_runtime(tmpdir, manifests={"trivy": {"tag": "abc"}})
    env = {"PATH": f"{bin}:{os.environ['PATH']}", "RUNTIME": "docker",
           "CONTAINER_STUB_LOG": str(log), "CONTAINER_STUB_BUILD": "1"}

Nothing here is a fallback inside the product: the product still calls the runtime it resolves, and
in the engine lanes that runtime is the real `docker`. Only the tier decides which binary that name
points at.

Stdlib only.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

#: The stub source. Written by stub_runtime() so a test never hand-writes a docker script.
STUB_SOURCE = r'''#!/usr/bin/env python3
"""Stub container runtime: records argv, answers per verb from a manifest (issue #6568)."""
import json, os, sys

argv = sys.argv[1:]
log = os.environ.get("CONTAINER_STUB_LOG", "")
manifests = json.loads(os.environ.get("CONTAINER_STUB_MANIFESTS", "{}"))
ok = os.environ.get("CONTAINER_STUB_" + (argv[0] if argv else "run").upper(), "1") == "1"

if log:
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(argv) + "\n")

verb = argv[0] if argv else ""
if verb in ("manifest", "manifest inspect"):
    ref = argv[-1]
    name = ref.split("/")[-1].split(":")[0]
    tag = manifests.get(name, {}).get("tag", "")
    if not tag:
        print("manifest unknown")
        sys.exit(1)
    print(json.dumps({"mediaType": "application/vnd.docker.distribution.manifest.v2+json",
                      "manifests": [{"digest": "sha256:" + tag}]}))
    sys.exit(0)
if verb in ("run", "build", "buildx", "pull", "push", "inspect", "login", "ps", "rm", "stop"):
    sys.exit(0 if ok else 1)
sys.exit(0 if ok else 1)
'''


def stub_runtime(root: str | Path, manifests: dict | None = None, **verbs: str) -> tuple[Path, Path]:
    """Write the stub `docker` binary into `root`, return (bin dir, log path).

    `manifests` answers registry lookups per image name; the `verbs` kwargs (e.g. build="0")
    decide which verb exits non-zero, so a test can make a build fail on purpose.
    """
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    binary = root / "docker"
    binary.write_text(STUB_SOURCE, encoding="utf-8")
    binary.chmod(0o755)
    log = root / "stub-calls.jsonl"
    log.write_text("", encoding="utf-8")
    os.environ["CONTAINER_STUB_LOG"] = str(log)
    os.environ["CONTAINER_STUB_MANIFESTS"] = json.dumps(manifests or {})
    for verb, value in verbs.items():
        os.environ[f"CONTAINER_STUB_{verb.upper()}"] = str(value)
    return root, log


def calls(log: Path) -> list[list[str]]:
    """Every argv the stub received, in order."""
    out = []
    for line in Path(log).read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out
