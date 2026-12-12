#!/usr/bin/env python3
"""The test-tier contract: which tests may start a container, and which must not (issue #6569).

Measured on origin/main 2bd3162c3: `scripts/ci_unit.py` drives `make test-unit`, which selects 339
modules from `tests/test_*.py` minus the 19 modules `tests/fixtures/unit-suite.json` excludes. Those
run inside `llgenie/test` on a runner with no GPU and no built engine image. The engine lanes build
an image and run its real binary: `.github/workflows/engine-build.yml` steps `make build-engine` (3
cells), `make test-engine-stage` (3), `make test-engine-install` (3) and `make test-engine` (12).
Both kinds of test reach for the same container runtime - `scripts/engine_image.py:117`,
`scripts/ci_images.py:62`, `scripts/scanner_image.py:45` and `scripts/security_scan.py:52` all
resolve `RUNTIME = os.environ.get("RUNTIME") or "docker"` and exec it - and six unit modules wrote
their own stand-in for that binary: `tests/test_security_scan.py` emits a stub `docker` script driven
by `DOCKER_STUB_*`, `tests/test_engine_dies_with_parent.py` intercepts argv,
`tests/test_check_engine_launchers.py` sets `engine_image.RUNTIME` and patches the call. Six stubs,
no contract, and nothing that could tell a stubbed launch from a real one.

The contract, enforced the way `scripts/check_task_shape.py` enforces the `proc-allow` rule - by
reading the AST of every unit-tier module and asking what it EXECUTES, never what a string literal
merely mentions:

  UNIT        every module `scripts/unit_tests.py` selects. It MAY read live external state
              (GitHub, GHCR, the Hugging Face card) and MAY exercise the launch code, but it MUST
              NOT exec a real container daemon: every runtime invocation goes through the stub seam
              (`scripts/container_stub.py`). It must not exec an engine build.
  INTEGRATION `.github/workflows/engine-build.yml`: the engine image build and the real CLI/binary
              smoke, for real, never from the unit job - and the smoke must follow its build.
  LIVE        the downloads and hardware checks the roster keeps out of the hermetic suite, each with
              the make target that runs it.

Two commands:

  python3 scripts/test_tiers.py check    exit 1, one line per finding
  python3 scripts/test_tiers.py report   the census: modules per tier, every daemon exec and how it
                                         is stubbed, every integration target and its lane

Stdlib only: `ci-unit` runs it on a bare host, like `scripts/check_workflows.py`.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ENGINE_LANE = ".github/workflows/engine-build.yml"
ROSTER = "tests/fixtures/unit-suite.json"
#: The ONE stub runtime the unit tier may exec in place of the daemon.
STUB_SEAM = "scripts/container_stub.py"
#: The stub markers a unit module must name for its daemon exec to count as stubbed.
STUB_MARKERS = ("container_stub", "stub_runtime", "DOCKER_STUB", "RUNTIME_STUB")

#: Every call shape that executes an external command: subprocess directly, or the proc seam.
EXEC_FUNCS = {"run", "call", "check_output", "check_call", "Popen"}
PROC_FUNCS = {"run_live", "run_ok", "run_text", "run_checked", "run_bg", "spawn"}
#: A runtime token as the FIRST argv element: a literal daemon name or the RUNTIME variable.
DAEMON_TOKENS = {"docker", "nerdctl", "podman"}
#: An integration-tier target: the engine image build and the real CLI/binary smoke that proves it.
#: Each MUST be driven by the engine lane AND MUST NOT appear in the hermetic unit job.
INTEGRATION_TARGETS: tuple[str, ...] = (
    "build-engine",
    "test-engine-stage",
    "test-engine-install",
    "test-engine",
)
#: The entry point of the hermetic unit job, read for the rule below.
UNIT_JOB = "scripts/ci_unit.py"
#: An executed command that builds an engine image.
BUILD_RE = re.compile(r"buildx|build-engine|docker build")


def _read(root: Path, rel: str) -> str:
    try:
        return (root / rel).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def unit_modules(root: Path) -> list[str]:
    """The modules the hermetic unit suite selects: every test file minus the roster's exclusions.

    `scripts/unit_tests.py` computes the selection the same way - discovery from `tests/test_*.py`
    against `tests/fixtures/unit-suite.json` - so the tier gate reads the SAME roster rather than
    importing it (issue #6569, and the package-layer rule in `scripts/check_package_layers.py`).
    """
    roster = json.loads(_read(root, ROSTER) or "{}")
    excluded = set(roster.get("excluded", {}))
    return [f"tests/{p.name}" for p in sorted((root / "tests").glob("test_*.py"))
            if f"tests/{p.name}" not in excluded]


def _exec_commands(tree: ast.AST) -> list[tuple[int, list[str]]]:
    """Every external command the module EXECUTES, as (line, argv).

    Only genuine call sites count: a `subprocess.run` call whose first argument is a list, the
    `scripts/proc.py` seam, and a `make ...` invocation. A string literal inside an `assert "docker run" in text` is prose about a
    recipe, not an execution, and must not trip the tier rule.
    """
    out: list[tuple[int, list[str]]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else (func.id if isinstance(func, ast.Name) else "")
        if name not in EXEC_FUNCS | PROC_FUNCS:
            continue
        if not node.args:
            continue
        first = node.args[0]
        if isinstance(first, ast.List):
            argv = [_literal(e) for e in first.elts]
        elif isinstance(first, ast.Constant) and isinstance(first.value, str):
            argv = first.value.split()
        else:
            continue
        if argv and any(a for a in argv):
            out.append((node.lineno, argv))
    return out


def _literal(node: ast.AST) -> str:
    if isinstance(node, ast.Constant):
        return str(node.value)
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Call):
        return node.func.attr if isinstance(node.func, ast.Attribute) else (node.func.id if isinstance(node.func, ast.Name) else "")
    return ""


def unit_findings(root: Path, units: list[str]) -> list[dict]:
    bad: list[dict] = []
    for mod in units:
        text = _read(root, mod)
        if not text:
            continue
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        stubbed = any(marker in text for marker in STUB_MARKERS)
        for line, argv in _exec_commands(tree):
            head = argv[0]
            if head in DAEMON_TOKENS or head in ("RUNTIME", "runtime"):
                if not stubbed:
                    bad.append({
                        "key": "unit-daemon-exec-unstubbed",
                        "where": f"{mod}:{line}",
                        "detail": f"executes {argv[:3]} against the container daemon with no stub seam "
                                  f"({STUB_SEAM}) in scope - the unit tier may exercise launch code only "
                                  "against the stub (issue #6569)",
                    })
            joined = " ".join(a for a in argv if a)
            if BUILD_RE.search(joined):
                bad.append({
                    "key": "unit-executes-an-engine-build",
                    "where": f"{mod}:{line}",
                    "detail": f"executes `{joined}` - building an engine image is the integration tier "
                              "(engine-build.yml), never the hermetic unit job",
                })
    return bad


def integration_targets(root: Path) -> dict[str, int]:
    """The integration targets the engine lane actually runs, target -> lane steps."""
    lane = _read(root, ENGINE_LANE)
    return {t: len(re.findall(rf"make {re.escape(t)}\b", lane)) for t in INTEGRATION_TARGETS}


def unit_job_steps(root: Path) -> list[str]:
    """Every `make <target>` the hermetic unit job executes."""
    return re.findall(r'"make ([a-z0-9-]+)', _read(root, UNIT_JOB))


def live_targets(root: Path) -> dict[str, str]:
    roster = json.loads(_read(root, ROSTER) or "{}")
    return {mod: entry.get("target", "") for mod, entry in roster.get("excluded", {}).items()}


def make_target_exists(root: Path, target: str) -> bool:
    for mk in ("Makefile", "mk/engines.mk", "mk/install.mk", "mk/tests.mk", "mk/ci.mk", "mk/gates.mk", "mk/bots.mk"):
        if re.search(rf"^{re.escape(target)}:", _read(root, mk), re.M):
            return True
    return False


def findings(root: Path) -> list[dict]:
    units = unit_modules(root)
    bad = unit_findings(root, units)
    wired = integration_targets(root)
    for target in INTEGRATION_TARGETS:
        if not wired.get(target):
            bad.append({
                "key": "integration-target-unwired",
                "where": ENGINE_LANE,
                "detail": f"the contract names `{target}` as an integration-tier target but the engine "
                          "lane never runs it - the tier is a claim nothing proves",
            })
    for step in unit_job_steps(root):
        if step in INTEGRATION_TARGETS or re.search(r"build-engine|run-engine|test-engine|serve", step):
            bad.append({
                "key": "integration-target-in-unit-job",
                "where": UNIT_JOB,
                "detail": f"the hermetic unit job runs `{step}`, which builds or starts a real engine; "
                          "that is the integration tier and belongs to the engine lane (issue #6569)",
            })
    lane = _read(root, ENGINE_LANE)
    builds = [m.start() for m in re.finditer(r"make build-engine\b", lane)]
    for m in re.finditer(r"make (test-engine|test-engine-stage|test-published-engine)\b", lane):
        if not any(b < m.start() for b in builds):
            bad.append({
                "key": "integration-smoke-before-its-build",
                "where": ENGINE_LANE,
                "detail": f"`{m.group(0)}` runs before any `make build-engine` in the lane - the CLI "
                          "smoke has no image to run, so the integration tier proves nothing",
            })
    if not _read(root, STUB_SEAM):
        bad.append({
            "key": "stub-seam-missing",
            "where": STUB_SEAM,
            "detail": "the unit tier's stub runtime must live in one module, not in nine hand-written ones",
        })
    #: The contract is only a contract where the agent reads it: AGENTS.md carries the tier section,
    #: and the two profiles that write tests name the gate (issue #6569, the wiring rule).
    if not re.search(r"^#{2,3} The test tiers", _read(root, "AGENTS.md"), re.M):
        bad.append({
            "key": "contract-not-in-agents-md",
            "where": "AGENTS.md",
            "detail": "the tier contract is not written down where an implementer reads the rules",
        })
    for soul in ("agents/llgenie-tester/SOUL.md", "agents/llgenie-ci-pipelines-maintainer/SOUL.md"):
        if "check-test-tiers" not in _read(root, soul):
            bad.append({
                "key": "contract-not-in-profile-soul",
                "where": soul,
                "detail": "the profile that owns this tier does not name `make check-test-tiers`",
            })
    for mod, target in live_targets(root).items():
        if target and not make_target_exists(root, target):
            bad.append({
                "key": "live-target-dangling",
                "where": mod,
                "detail": f"excluded from the unit roster with target `{target}`, which no Makefile "
                          "declares - the check is dropped, not deferred",
            })
    return bad


def report(root: Path) -> int:
    units = unit_modules(root)
    stubbed = [m for m in units if any(k in _read(root, m) for k in STUB_MARKERS)]
    daemon = []
    for m in units:
        try:
            tree = ast.parse(_read(root, m))
        except SyntaxError:
            continue
        for line, argv in _exec_commands(tree):
            if argv[0] in DAEMON_TOKENS or argv[0] in ("RUNTIME", "runtime"):
                daemon.append((m, line, argv[:3]))
    integration = integration_targets(root)
    live = live_targets(root)
    print(f"[test-tiers] UNIT: {len(units)} module(s) in the hermetic selection")
    print(f"[test-tiers]   unit execs of the container runtime: {len(daemon)} "
          f"across {len({m for m, _, _ in daemon})} module(s), {len(stubbed)} module(s) using the stub seam")
    for m, line, argv in daemon:
        print(f"[test-tiers]   {m}:{line} {argv}")
    print(f"[test-tiers] INTEGRATION: {len(integration)} target(s) run by {ENGINE_LANE}")
    for target, steps in integration.items():
        print(f"[test-tiers]   {target}: {steps} lane step(s)")
    print(f"[test-tiers] LIVE: {len(live)} module(s) excluded from the unit roster with a target")
    bad = findings(root)
    if bad:
        for f in bad:
            print(f"[test-tiers] FINDING {f['key']} in {f['where']}: {f['detail']}")
        print(f"[test-tiers] FAIL {len(bad)} tier violation(s)")
        return 1
    print("[test-tiers] OK every unit daemon exec is stubbed and every integration target is wired")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="The test-tier contract (issue #6569)")
    ap.add_argument("verb", choices=("check", "report"))
    ap.add_argument("--root", default=str(REPO))
    args = ap.parse_args()
    root = Path(args.root).resolve()
    if args.verb == "check":
        bad = findings(root)
        for f in bad:
            print(f"[test-tiers] {f['key']} in {f['where']}: {f['detail']}")
        if bad:
            print(f"[test-tiers] FAIL {len(bad)} tier violation(s)")
            return 1
        print("[test-tiers] OK every unit daemon exec is stubbed and every integration target is wired")
        return 0
    return report(root)


if __name__ == "__main__":
    sys.exit(main())
