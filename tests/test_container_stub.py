"""Tests for scripts/container_stub.py, the unit tier's one stub runtime (issue #6568).

The shim is a real executable run by real subprocesses: the tests assert on the argv the shim
recorded and on the exit codes it produced. Nothing in the product is mocked — the product resolves
`RUNTIME` and execs whatever the PATH holds, which is exactly what these tests do.
"""
from __future__ import annotations

import json
import os
import subprocess

from scripts.container_stub import calls, stub_runtime


def _run(bin_dir, *argv):
    return subprocess.run([str(bin_dir / "docker")] + list(argv),
                          capture_output=True, text=True)


def test_the_shim_is_executable_and_records_every_invocation(tmp_path):
    bin_dir, log = stub_runtime(tmp_path)
    first = _run(bin_dir, "run", "--rm", "img")
    second = _run(bin_dir, "ps", "--format", "{{.Names}}")
    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    assert calls(log) == [["run", "--rm", "img"], ["ps", "--format", "{{.Names}}"]]


def test_manifest_inspect_answers_from_the_manifest_and_fails_for_an_unknown_image(tmp_path):
    bin_dir, log = stub_runtime(tmp_path, manifests={"trivy": {"tag": "075106faf4ba"}})
    known = _run(bin_dir, "manifest", "inspect", "ghcr.io/asimov-agent/llgenie/trivy:075106faf4ba")
    assert known.returncode == 0, known.stderr
    digest = json.loads(known.stdout)["manifests"][0]["digest"]
    assert digest == "sha256:075106faf4ba", digest
    unknown = _run(bin_dir, "manifest", "inspect", "ghcr.io/x/syft:1844da087d23")
    assert unknown.returncode == 1 and "manifest unknown" in unknown.stdout
    assert [c[0] for c in calls(log)] == ["manifest", "manifest"]


def test_a_verb_can_be_made_to_fail_on_purpose(tmp_path):
    """Scenario: a verb can be made to fail on purpose."""
    bin_dir, log = stub_runtime(tmp_path, build="0")
    assert _run(bin_dir, "build", "-t", "img").returncode == 1
    assert _run(bin_dir, "run", "--rm", "img").returncode == 0
    assert calls(log) == [["build", "-t", "img"], ["run", "--rm", "img"]]


def test_the_shim_is_found_by_name_when_the_bin_dir_is_first_on_path(tmp_path):
    """The product resolves `RUNTIME` as a bare name; the seam works through PATH, not a patch."""
    bin_dir, log = stub_runtime(tmp_path)
    env = dict(os.environ, PATH=f"{bin_dir}:{os.environ['PATH']}", RUNTIME="docker")
    result = subprocess.run(["docker", "run", "--rm", "img"], env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert calls(log) == [["run", "--rm", "img"]]
