#!/usr/bin/env python3
"""The strata stamp gate reads the committed engine params, not a mock (issue #6230).

Each scenario builds a fixture repo of the same shape the gate reads — a params file with
variants and a Dockerfile per backend — and asserts the gate's verdict on it.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import strata_build_stamp  # noqa: E402

REPO = Path(__file__).resolve().parents[1]

COMPILE = ("cd {src} && py/bin/python -c 'import setup; setup.cmake_build(setup.ROOT, "
           "setup.ROOT/\"build\",\"strata\",[\"-DSTRATA_ENABLE_CUDA=ON\"],None,\"b.bat\"); "
           "eng=setup.ROOT/\"engine\"; eng.mkdir(exist_ok=True); import json; "
           "(eng/\"BUILD.json\").write_text(json.dumps(dict(source=\"local\"), indent=1))'")
VERIFY = "cd {src} && test -f engine/BUILD.json && test -x engine/strata && cat engine/BUILD.json"
DOCKERFILE = "RUN python3 engine_runner.py install params.json\n"


def _tree(variants: dict, dockerfiles: dict | None = None) -> Path:
    import tempfile

    root = Path(tempfile.mkdtemp(prefix="strata-stamp-"))
    params_dir = root / "containers" / "engines" / "params"
    docker_dir = root / "containers" / "engines" / "dockerfiles" / "strata"
    params_dir.mkdir(parents=True)
    docker_dir.mkdir(parents=True)
    params = {"id": "strata", "pinned": "0a80d5e5", "variants": variants}
    (params_dir / "strata.json").write_text(json.dumps(params), encoding="utf-8")
    for arch in (dockerfiles if dockerfiles is not None else variants):
        (docker_dir / f"Dockerfile.{arch}").write_text((dockerfiles or {}).get(arch, True) and DOCKERFILE or "",
                                                       encoding="utf-8")
    return root


def test_a_variant_that_stamps_and_verifies_passes():
    # Given a strata variant that writes the stamp and then checks it
    root = _tree({"cuda": {"binary": "{src}/engine/strata", "install": [COMPILE, VERIFY]}})
    # When the gate runs
    assert strata_build_stamp.cmd_check(argparse_root(root)) == 0
    assert strata_build_stamp.cmd_report(argparse_root(root)) == 0


def test_a_variant_without_the_stamp_check_is_a_finding():
    # Given a variant that compiles but never checks the stamp
    root = _tree({"cuda": {"binary": "{src}/engine/strata", "install": [COMPILE]}})
    # Then the gate is RED and names the variant and the missing check
    assert strata_build_stamp.cmd_check(argparse_root(root)) == 1
    kinds = {f["kind"] for f in strata_build_stamp.findings(root)}
    assert "stamp-not-verified" in kinds


def test_verifying_before_the_compile_that_writes_the_stamp_is_a_finding():
    # Given a variant that checks the stamp before the step that writes it
    root = _tree({"rocm": {"binary": "{src}/engine/strata", "install": [VERIFY, COMPILE]}})
    # Then the ordering is reported
    assert strata_build_stamp.cmd_check(argparse_root(root)) == 1
    assert any(f["kind"] == "verify-before-compile" for f in strata_build_stamp.findings(root))


def test_a_stamp_path_other_than_the_binary_directory_is_a_finding():
    # Given a variant whose stamp is in engine/ but whose binary is advertised elsewhere
    root = _tree({"cuda": {"binary": "{src}/dist/strata", "install": [COMPILE, VERIFY]}})
    # Then the mismatch is reported
    assert strata_build_stamp.cmd_check(argparse_root(root)) == 1
    assert any(f["kind"] == "stamp-path-mismatch" for f in strata_build_stamp.findings(root))


def test_a_dockerfile_that_never_runs_the_install_is_a_finding():
    # Given a variant whose Dockerfile does not run engine_runner.py install
    root = _tree({"cuda": {"binary": "{src}/engine/strata", "install": [COMPILE, VERIFY]}},
                 dockerfiles={"cuda": False})
    # Then the gate says the stamp steps never run in the build
    assert strata_build_stamp.cmd_check(argparse_root(root)) == 1
    assert any(f["kind"] == "install-not-run" for f in strata_build_stamp.findings(root))


def test_the_report_prints_and_never_fails():
    # Given a broken variant
    root = _tree({"cuda": {"binary": "{src}/engine/strata", "install": [COMPILE]}})
    # Then the report still exits zero and names the finding
    assert strata_build_stamp.cmd_report(argparse_root(root)) == 0


def test_the_committed_strata_params_pass_the_gate():
    # Given the tree as it stands on main
    # Then every strata variant writes engine/BUILD.json and verifies it in the same cell
    assert strata_build_stamp.cmd_check(argparse_root(REPO)) == 0
    census = strata_build_stamp.census(REPO)
    assert census["engine"] == "strata"
    for row in census["variants"]:
        assert row["writes_stamp"] and row["verifies_stamp"], row


def argparse_root(root: Path):
    import argparse

    return argparse.Namespace(root=str(root))
