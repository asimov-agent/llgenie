"""Engine image binary version check (host-side; docker is required).

Run after `make install` / `make build-engine` for every built engine image,
skipping the Metal/Apple-Silicon-only variant. Requires docker: it launches the
image and asserts the entrypoint `version` (alias of detect) reports text. This
is the "at least --version works" guarantee for engines that cannot serve on the
current host (e.g. GPU images on a GPU-less runner).

    LLGENIE_TEST_ENGINE=llama.cpp LLGENIE_TEST_ARCH=cpu \
        python3 -m pytest tests/test_engine_version.py -q
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
from scripts import engine_image as ei


def test_engine_binary_reports_a_version():
    engine = os.environ.get("LLGENIE_TEST_ENGINE", "")
    arch = os.environ.get("LLGENIE_TEST_ARCH", "")
    if not (engine and arch):
        pytest.fail("LLGENIE_TEST_ENGINE/LLGENIE_TEST_ARCH are not set: run through "
                    "`make test-engine-image ENGINE=<id> ARCH=<arch>`")

    spec = ei.resolve(engine, None, arch)
    r = subprocess.run([ei.RUNTIME, "run", "--rm", spec["tag"], "version"],
                       capture_output=True, text=True, timeout=300)
    out = (r.stdout + r.stderr).strip()
    assert r.returncode == 0, f"{engine}/{arch} `version` exited {r.returncode}: {out}"
    assert out, f"{engine}/{arch} `version` printed nothing"
    print(f"[version] {engine}/{arch}: {out.splitlines()[-1]}")


def test_engine_binary_answers_the_flags_a_user_types(capsys):
    """Every documented flag, and both flag families, answered by the built image's binary.

    The `version` entrypoint above proves the IMAGE reports a version. This proves the BINARY answers
    the flags a user actually types — and it names the flag that did not, instead of passing on
    whichever spelling happened to work (issue #580).

    The verdict comes from `engine_image.binary_file_works`, the function `make test-engine-image` runs
    for every row, and NOT from a probe written here (issue #634): the local copy forgot to pass the
    cell's engine id and variant to `decide()`, so the `DEVICE_ONLY` exemption was looked up under
    `("", "")` and the four device-only cells (vllm cuda/rocm, tensorrt-llm cuda, mlx cuda) went red
    with `and / is NOT on the device-only exemption list`.
    """
    engine = os.environ.get("LLGENIE_TEST_ENGINE", "")
    arch = os.environ.get("LLGENIE_TEST_ARCH", "")
    if not (engine and arch):
        pytest.fail("LLGENIE_TEST_ENGINE/LLGENIE_TEST_ARCH are not set: run through "
                    "`make test-engine-image ENGINE=<id> ARCH=<arch>`")

    # Given the built image's manifest entry for this variant
    spec = ei.resolve(engine, None, arch)
    entry = ei.binary_manifest(spec["id"], spec["variant"])
    binary = str(entry.get("binary") or "")
    assert binary, f"{engine}/{arch}: binaries.json carries no binary"

    # When  the product's own probe runs every flag a user types inside the image
    rc = ei.binary_file_works(spec)
    out = capsys.readouterr().out

    # Then  the row's verdict is green, and the per-flag table it printed is the evidence
    assert rc == 0, f"{engine}/{arch} binary {binary} failed the flag check:\n{out[-4000:]}"
    assert "[engine-image]" in out, out


# Strata 0.2.16+ moved every entry point into terminal/: the venv, setup.py, the built
# engine and its stamp all live under src/terminal (issue #3543). A probe that reads the root
# layout finds no stamp and the verify stage reddens on a pip-sane image.
STRATA_SRC = "/opt/llgenie/engines/strata/src/terminal"
STRATA_STAMP = "engine/BUILD.json"
STRATA_BIN = "engine/strata"


def strata_probe_script(src: str) -> str:
    """The shell the verify stage runs inside the strata image.

    The stamp check comes first and exits 1 when the file is absent, so a
    never-built engine cannot slip past the return-code assert into the parser
    as an empty stdout (issue #6231): the `|| true` that used to trail the whole
    chain swallowed exactly that case.
    """
    return (
        f"cd {src} && "
        f"if test -f {STRATA_STAMP}; then cat {STRATA_STAMP}; "
        f"else echo 'MISSING-BUILD-STAMP'; exit 1; fi; "
        f"echo '---'; "
        f"objdump -d --no-show-raw-insn {STRATA_BIN} --disassemble=ggml_cpu_init | grep -c zmm || true"
    )


def parse_strata_probe(stdout: str, tag: str) -> tuple[dict, int]:
    """(stamp dict, AVX-512 zmm count) — names the tag when the stamp is missing."""
    if "---" not in stdout:
        raise AssertionError(
            f"{tag}: the image carries no {STRATA_STAMP} to read "
            f"(probe stdout: {stdout.strip()!r})"
        )
    meta_txt, zmm = stdout.rsplit("---", 1)
    return json.loads(meta_txt), int(zmm.strip() or 0)


def test_strata_engine_runs_on_avx2_cpus_and_setup_reuses_it():
    """Strata only: the engine compiled into the image must run on an AVX2 CPU without
    AVX-512 (Intel 12th-14th gen, the RTX 4090 laptop it crashed on). Built with ggml's
    -march=native on an AVX-512 CI runner, ggml_cpu_init (run at every start, before any
    runtime dispatch) held a zmm instruction: SIGILL at start. STRATA_PORTABLE=ON (Strata's
    own release build) pins ggml to AVX2. The image must also carry engine/BUILD.json in
    the form setup.py writes, so setup reuses the engine instead of recompiling it (with
    -march=native, on the user's CPU) at every container start."""
    engine = os.environ.get("LLGENIE_TEST_ENGINE", "")
    arch = os.environ.get("LLGENIE_TEST_ARCH", "")
    if engine != "strata":
        print(f"[portable] {engine or '-'}/{arch or '-'}: not Strata, nothing to check")
        return
    spec = ei.resolve(engine, None, arch)
    r = subprocess.run([ei.RUNTIME, "run", "--rm", "--entrypoint", "bash", spec["tag"],
                        "-c", strata_probe_script(STRATA_SRC)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, (
        f"{spec['tag']}: strata probe failed "
        f"(no {STRATA_STAMP} under {STRATA_SRC}): {r.stdout}\n{r.stderr}"
    )
    meta, zmm = parse_strata_probe(r.stdout, spec["tag"])
    assert meta["source"] == "local" and meta.get("src"), meta
    assert zmm == 0, f"{engine}/{arch}: ggml_cpu_init uses AVX-512 (zmm): SIGILL on AVX2 CPUs"
    # setup.py's own check accepts the shipped engine (no recompile)
    check = (f"cd {STRATA_SRC} && py/bin/python -c 'import json,setup; m=json.load(open(\"engine/BUILD.json\")); "
             "print(m[\"src\"] == setup.source_hash(setup.ENGINE_SOURCES))'")
    r = subprocess.run([ei.RUNTIME, "run", "--rm", "--entrypoint", "bash", spec["tag"], "-c", check],
                       capture_output=True, text=True, timeout=300)
    assert r.stdout.strip().splitlines()[-1] == "True", r.stdout + r.stderr
    print(f"[portable] strata/{arch}: no AVX-512 in ggml_cpu_init, BUILD.json matches setup.py")


def test_the_probe_exits_loud_when_the_image_has_no_build_stamp(tmp_path):
    """Hermetic proof of the fix: the shell the verify stage runs exits 1 and names
    the missing stamp, instead of returning 0 with an empty stdout that the parser
    later mis-reads as `ValueError: not enough values to unpack` (issue #6231)."""
    src = tmp_path / "src"
    (src / "engine").mkdir(parents=True)
    (src / "engine" / "strata").write_text("")  # the binary, no stamp beside it
    r = subprocess.run(["bash", "-c", strata_probe_script(str(src))],
                       capture_output=True, text=True)
    assert r.returncode == 1, f"the probe must fail when engine/BUILD.json is absent: {r.stdout}"
    assert "MISSING-BUILD-STAMP" in r.stdout, r.stdout
    with pytest.raises(AssertionError) as exc:
        parse_strata_probe(r.stdout, "llgenie/strata:3cc9d598-11407e45-rocm")
    assert "engine/BUILD.json" in str(exc.value)
    assert "3cc9d598-11407e45-rocm" in str(exc.value), str(exc.value)


def test_the_probe_splits_the_stamp_from_the_zmm_count(tmp_path):
    src = tmp_path / "src"
    eng = src / "engine"
    eng.mkdir(parents=True)
    eng.joinpath("BUILD.json").write_text(json.dumps({"source": "local", "src": "abc123"}, indent=1))
    eng.joinpath("strata").write_text("")
    r = subprocess.run(["bash", "-c", strata_probe_script(str(src))],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    meta, zmm = parse_strata_probe(r.stdout, "llgenie/strata:3cc9d598-11407e45-rocm")
    assert meta["source"] == "local" and meta["src"] == "abc123", meta
    assert zmm == 0, r.stdout


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
