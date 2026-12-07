#!/usr/bin/env python3
"""Assert every engine stage that pulls an upstream base refreshes its distro snapshot.

Why (issue #4984): a generated engine Dockerfile that starts from an upstream image
(`FROM nvidia/cuda:…@sha256:…`, `FROM rocm/pytorch:…`) inherits the apt snapshot that image
baked in. `apt-get install` never upgrades a package the base already shipped, so a distro
advisory with a fix upstream stays inside the image through every rebuild — 329 open issues
named `linux-libc-dev` on 2026-12-05 for exactly that reason. The shared toolchain base
(`containers/engines/base/Dockerfile.<backend>`) already runs `apt-get upgrade`; every other
stage must do the same.

    make check-engine-distro-refresh        # every committed engine Dockerfile
    make -s check-engine-distro-refresh FILE=<path>   # one file, for a failing repro

Stdlib only: the unit suite imports this module on a bare host.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DOCKERFILES = REPO / "containers" / "engines" / "dockerfiles"
#: The shared toolchain base refreshes itself; a stage derived from it needs no second pass.
BASE_STAGE = re.compile(r"FROM\s+llgenie/base-[a-z]+")
INSTALL = re.compile(r"apt-get install")
UPGRADE = re.compile(r"apt-get upgrade")


def stages(text: str) -> list[tuple[str, str]]:
    """(FROM line, stage body) for every stage in a Dockerfile, in build order."""
    out: list[tuple[str, str]] = []
    for line in text.splitlines():
        if line.strip().startswith("FROM "):
            out.append((line.strip(), ""))
        elif out:
            out[-1] = (out[-1][0], out[-1][1] + line + "\n")
    return out


def findings(text: str, label: str) -> list[str]:
    """A stage installs from apt on an upstream base without upgrading the distro first."""
    problems = []
    for from_line, body in stages(text):
        if not INSTALL.search(body):
            continue
        if BASE_STAGE.search(from_line):
            continue
        if not UPGRADE.search(body):
            problems.append(f"{label}: stage '{from_line}' installs with apt but never runs "
                           "`apt-get upgrade`, so the base's frozen distro snapshot ships "
                           "unchanged (issue #4984)")
    return problems


def check(path: Path) -> list[str]:
    return findings(path.read_text(encoding="utf-8"), str(path.relative_to(REPO)))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Assert every engine stage that pulls an "
                                             "upstream base runs apt-get upgrade before installing.")
    ap.add_argument("--file", help="check one Dockerfile instead of the committed fleet")
    args = ap.parse_args(argv)

    if args.file:
        problems = check(Path(args.file))
        total = 1
    else:
        files = sorted(DOCKERFILES.glob("*/Dockerfile.*"))
        problems = [p for f in files for p in check(f)]
        total = len(files)
        if not files:
            print("[check-engine-distro-refresh] no engine Dockerfiles to read — the gate "
                  "cannot pass vacuously", file=sys.stderr)
            return 1

    if problems:
        for p in problems:
            print(f"[check-engine-distro-refresh] MISSING REFRESH: {p}", file=sys.stderr)
        print(f"[check-engine-distro-refresh] {len(problems)} stage(s) of {total} file(s) "
              "ship a frozen distro snapshot", file=sys.stderr)
        return 1
    print(f"[check-engine-distro-refresh] OK: every apt stage of {total} engine Dockerfile(s) "
          "refreshes the distro snapshot before installing (issue #4984)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
