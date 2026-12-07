#!/usr/bin/env python3
"""The strata cells must stamp the engine they compile (issue #6230).

`skills/engines/strata/SKILL.md` generates the install steps that run inside the image
build. Strata's `setup.py` reuses the compiled engine only when `engine/BUILD.json` sits
next to it; a cell that never wrote that stamp recompiles the engine on every container
start, and the verify stage can only report an empty probe. This module is the body of:

  make strata-stamp-report      print what each strata variant does with its stamp (exits 0)
  make check-strata-build-stamp fail RED on a variant that compiles without stamping or
                                verifying, or whose stamp path is not the binary's (exits 1)

Nothing is mocked: the gate reads the committed params the image build actually runs and
the Dockerfile that runs them, and the tests point it at a fixture of the same shape.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PARAMS_PATH = REPO / "containers" / "engines" / "params" / "strata.json"
SKILL_PATH = REPO / "skills" / "engines" / "strata" / "SKILL.md"
DOCKERFILE_DIR = REPO / "containers" / "engines" / "dockerfiles" / "strata"

STAMP = "engine/BUILD.json"
WRITE_RE = re.compile(r"BUILD\.json\"\)\.write_text")
VERIFY_RE = re.compile(r"test -f (?:\S*/)?engine/BUILD\.json")
INSTALL_RE = re.compile(r"engine_runner\.py install")
SKILL_BINARY_RE = re.compile(r"^binary:\s*\"([^\"]+)\"", re.MULTILINE)


def _skill_binary(skill: Path) -> str:
    """The engine the cell advertises, as the engine skill declares it."""
    if not skill.exists():
        return ""
    match = SKILL_BINARY_RE.search(skill.read_text(encoding="utf-8"))
    return match.group(1) if match else ""


def _variants(params: dict) -> list[tuple[str, dict]]:
    variants = params.get("variants") or {}
    if isinstance(variants, list):
        return [(str(v.get("backend") or v.get("id") or i), v) for i, v in enumerate(variants)]
    return [(str(name), v) for name, v in variants.items()]


def _dockerfile(arch: str) -> Path:
    return DOCKERFILE_DIR / f"Dockerfile.{arch}"


def findings(root: Path = REPO) -> list[dict]:
    """One finding per strata variant that does not stamp-and-verify its engine."""
    params_path = root / "containers" / "engines" / "params" / "strata.json"
    out: list[dict] = []
    if not params_path.exists():
        return [{"kind": "no-params", "detail": f"{params_path.relative_to(root)} does not exist"}]
    params = json.loads(params_path.read_text(encoding="utf-8"))
    skill_binary = _skill_binary(root / "skills" / "engines" / "strata" / "SKILL.md")
    for backend, variant in _variants(params):
        steps = [str(s) for s in (variant.get("install") or [])]
        binary = str(variant.get("binary") or skill_binary or "")
        write_at = next((i for i, s in enumerate(steps) if WRITE_RE.search(s)), None)
        verify_at = next((i for i, s in enumerate(steps) if VERIFY_RE.search(s)), None)

        if write_at is None:
            out.append({"kind": "stamp-not-written", "backend": backend,
                        "detail": f"{backend}: no install step writes {STAMP}"})
        if verify_at is None:
            out.append({"kind": "stamp-not-verified", "backend": backend,
                        "detail": f"{backend}: no install step checks `test -f {STAMP}`"})
        if write_at is not None and verify_at is not None and verify_at < write_at:
            out.append({"kind": "verify-before-compile", "backend": backend,
                        "detail": f"{backend}: the stamp check (step {verify_at}) runs before the "
                                  f"compile that writes it (step {write_at})"})

        stamp_dir = STAMP.rsplit("/", 1)[0]
        if binary:
            binary_dir = binary.rsplit("/", 1)[0]
            if binary_dir and not binary_dir.endswith(stamp_dir):
                out.append({"kind": "stamp-path-mismatch", "backend": backend,
                            "detail": f"{backend}: the stamp lives at {STAMP} but the binary the "
                                      f"cell advertises is {binary}"})

        dockerfile = root / "containers" / "engines" / "dockerfiles" / "strata" / f"Dockerfile.{backend}"
        if not dockerfile.exists():
            out.append({"kind": "no-dockerfile", "backend": backend,
                        "detail": f"{backend}: no Dockerfile, so the install steps never run in a build"})
        elif not INSTALL_RE.search(dockerfile.read_text(encoding="utf-8")):
            out.append({"kind": "install-not-run", "backend": backend,
                        "detail": f"{backend}: Dockerfile.{backend} does not run engine_runner.py install, "
                                  f"so neither the stamp write nor its check executes"})
    return out


def census(root: Path = REPO) -> dict:
    params = json.loads((root / "containers" / "engines" / "params" / "strata.json").read_text(encoding="utf-8"))
    skill_binary = _skill_binary(root / "skills" / "engines" / "strata" / "SKILL.md")
    rows = []
    for backend, variant in _variants(params):
        steps = [str(s) for s in (variant.get("install") or [])]
        rows.append({
            "backend": backend,
            "steps": len(steps),
            "writes_stamp": any(WRITE_RE.search(s) for s in steps),
            "verifies_stamp": any(VERIFY_RE.search(s) for s in steps),
            "binary": str(variant.get("binary") or skill_binary or ""),
        })
    return {"engine": params.get("id", "strata"), "pinned": params.get("pinned"), "variants": rows}


def cmd_report(args: argparse.Namespace) -> int:
    root = Path(args.root)
    data = census(root)
    print(f"[strata-stamp] engine={data['engine']} pinned={data['pinned']}")
    for row in data["variants"]:
        print(f"  {row['backend']}: {row['steps']} install step(s), stamp written={row['writes_stamp']}, "
              f"stamp verified={row['verifies_stamp']}, binary={row['binary']}")
    found = findings(root)
    if found:
        print(f"[strata-stamp] {len(found)} finding(s):")
        for f in found:
            print(f"  {f['kind']}: {f['detail']}")
    else:
        print("[strata-stamp] every strata variant stamps its engine and checks the stamp in the same cell")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    root = Path(args.root)
    found = findings(root)
    if found:
        print(f"[strata-stamp] ERROR: {len(found)} violation(s) (issue #6230)")
        for f in found:
            print(f"  {f['kind']}: {f['detail']}")
        return 1
    print(f"[strata-stamp] OK: every strata variant writes {STAMP} and verifies it in the "
          f"cell that compiles the engine (issue #6230)")
    return 0


def main(argv: list[str] | None = None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=str(REPO), help="repo root to read (default: this repo)")
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("report", parents=[common], help="print the stamp census, never fail")
    sub.add_parser("check", parents=[common], help="fail RED on a cell that does not stamp and verify")
    args = parser.parse_args(argv)
    return {"report": cmd_report, "check": cmd_check}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
