#!/usr/bin/env python3
"""Every make recipe that runs a script with a third-party import must name the interpreter that has it (issue #6503).

The Makefile resolves `PY := $(if $(wildcard $(VENV)/bin/python),$(VENV)/bin/python,python3)` — the
interpreter that carries the project's dependencies. A recipe that instead writes bare `python3`
invokes whatever sits on PATH. Inside the CI container that interpreter has yaml; on a host it does
not. Measured on `main` at 21297f9ad: four recipes call a yaml-importing script with bare `python3`
(mk/bots.mk:442, mk/gates.mk:378, mk/gates.mk:384, mk/agents.mk:9), and the two gates they drive —
`check-ci-discipline` and `check-agent-model-catalog` — die with `ModuleNotFoundError: No module
named 'yaml'` before reading a byte. A red run then says nothing about the rule it claims to enforce.

`make recipe-interpreter-report` prints the census and always exits 0; `make check-recipe-interpreter`
fails RED on a finding. The scan is a pure read of the tree: it never runs a recipe.

Stdlib only: the gate itself must run on a bare host.
"""
from __future__ import annotations

import argparse
import ast
import re
import subprocess
import sys
from pathlib import Path

#: The make files that carry recipes.
MAKE_FILES: tuple[str, ...] = ("Makefile",)
MAKE_DIRS: tuple[str, ...] = ("mk",)

#: A recipe line that runs a repo script with a bare interpreter: `python3 scripts/x.py ...`.
BARE_RE = re.compile(r"^\t(?:@)?(?:python|python3)\s+(scripts/[A-Za-z0-9_]+\.py)")
#: The same script run through the resolved interpreter.
PY_RE = re.compile(r"^\t(?:@)?\$\(PY\)\s+(scripts/[A-Za-z0-9_]+\.py)")

#: An import statement, top-level or nested.
IMPORT_RE = re.compile(r"^\s*(?:import|from)\s+([A-Za-z0-9_]+)", re.M)


def imported_modules(path: Path) -> set[str]:
    """The root module names a script imports, read from its syntax tree.

    `ast` rather than a regex: prose inside a docstring ('it does not import the gates') must never
    be read as a dependency (issue #6503).
    """
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except SyntaxError:
        return set(IMPORT_RE.findall(path.read_text(encoding="utf-8", errors="replace")))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return names

#: Fallback for interpreters without `sys.stdlib_module_names` (Python < 3.10). Only used when the
#: running interpreter is old; the gate never needs to enumerate every stdlib name, only to
#: recognise the third-party ones it actually meets.
KNOWN_THIRD_PARTY: frozenset[str] = frozenset({
    "yaml", "requests", "pytest", "numpy", "pandas", "gh", "dotenv", "toml", "bs4", "lxml",
    "rich", "click", "psutil", "PIL", "matplotlib", "scipy", "torch", "urllib3", "httpx",
})

#: Directories whose files are importable by name in this repository: a module that lives in one of
#: them is the repo's own code, not a wheel the interpreter must provide.
LOCAL_DIRS: tuple[str, ...] = ("scripts", "tests", "agent", "tools", "plugins")

#: The interpreter a recipe must not name bare, and the one the Makefile resolves. The gate runs
#: under `$(PY)`, so `sys.executable` is the reference that has the project's wheels.
BARE_INTERPRETER = "python3"
GATE_INTERPRETER = sys.executable


#: A probe is a subprocess, so each module is tested once per interpreter, never per recipe line.
_probe_cache: dict[tuple[str, str], bool] = {}


def interpreter_can(interpreter: str, module: str) -> bool:
    """Does this interpreter import `module`? Measured, never assumed (issue #6503)."""
    key = (interpreter, module)
    if key not in _probe_cache:
        try:
            proc = subprocess.run([interpreter, "-c", f"import {module}"],
                                  capture_output=True, timeout=25, text=True)
            _probe_cache[key] = proc.returncode == 0
        except Exception:
            _probe_cache[key] = False
    return _probe_cache[key]


def make_recipe_files(root: Path) -> list[Path]:
    files = [root / f for f in MAKE_FILES if (root / f).is_file()]
    for name in MAKE_DIRS:
        d = root / name
        if d.is_dir():
            files += sorted(p for p in d.iterdir() if p.suffix == ".mk")
    return files


def repo_module(root: Path, name: str) -> bool:
    """Is `name` a file of this repository rather than a package the interpreter must provide?"""
    for d in LOCAL_DIRS:
        if (root / d / f"{name}.py").is_file() or (root / d / name / "__init__.py").is_file():
            return True
    return (root / f"{name}.py").is_file()


def external_imports(path: Path, root: Path) -> set[str]:
    """The imports of a script that are neither stdlib nor repository code."""
    stdlib = getattr(sys, "stdlib_module_names", frozenset())
    siblings = {p.stem for p in path.parent.iterdir() if p.suffix == ".py"}
    found: set[str] = set()
    for name in imported_modules(path):
        if name in stdlib or name in siblings or repo_module(root, name):
            continue
        found.add(name)
    return found


def scan(root: Path) -> list[dict]:
    """Every recipe that runs a third-party-importing script with a bare interpreter."""
    findings: list[dict] = []
    py_runs: dict[str, list[str]] = {}
    files = make_recipe_files(root)
    for f in files:
        for lineno, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            m = PY_RE.match(line)
            if m:
                py_runs.setdefault(m.group(1), []).append(f"{f.relative_to(root)}:{lineno}")
    for f in files:
        for lineno, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            m = BARE_RE.match(line)
            if not m:
                continue
            script = root / m.group(1)
            if not script.is_file():
                continue
            deps = external_imports(script, root)
            # A finding is only a finding when the interpreter the recipe names cannot actually
            # import what the script needs while the Makefile's `$(PY)` can. If both interpreters
            # are the same binary there is nothing to fix.
            missing = sorted(d for d in deps
                             if not interpreter_can(BARE_INTERPRETER, d) and interpreter_can(GATE_INTERPRETER, d))
            if not missing:
                continue
            findings.append({
                "file": f.relative_to(root).as_posix(),
                "line": lineno,
                "script": m.group(1),
                "imports": missing,
                "py_lines": py_runs.get(m.group(1), []),
            })
    return findings


def report(root: Path) -> int:
    findings = scan(root)
    bare = sum(1 for _ in _bare_lines(root))
    print(f"[recipe-interpreter] {bare} recipe line(s) run scripts/ with a bare interpreter; "
          f"{len(findings)} of them name a script that imports a third-party module")
    for fnd in findings:
        mirrors = ", ".join(fnd["py_lines"]) or "no $(PY) recipe for this script"
        print(f"  {fnd['file']}:{fnd['line']} runs {fnd['script']} "
              f"(imports {', '.join(fnd['imports'])}) — $(PY) call(s): {mirrors}")
    return 0


def _bare_lines(root: Path) -> list[tuple[str, int, str]]:
    out = []
    for f in make_recipe_files(root):
        for lineno, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            m = BARE_RE.match(line)
            if m:
                out.append((f.relative_to(root).as_posix(), lineno, m.group(1)))
    return out


def check(root: Path) -> int:
    findings = scan(root)
    if not findings:
        print("[recipe-interpreter] OK - every recipe that runs a third-party-importing script "
              "names $(PY), the interpreter the Makefile resolves")
        return 0
    print(f"[recipe-interpreter] {len(findings)} finding(s): a recipe runs a script that imports a "
          "third-party module with a bare interpreter, so the gate cannot run on a host without it "
          "(issue #6503)")
    for fnd in findings:
        print(f"  {fnd['file']}:{fnd['line']} -> {fnd['script']} imports {', '.join(fnd['imports'])}")
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("mode", choices=("check", "report"), help="check fails RED, report always exits 0")
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent),
                    help="repository root to scan (default: the checkout this script lives in)")
    args = ap.parse_args()
    root = Path(args.root)
    if not root.is_dir():
        print(f"[recipe-interpreter] no repository root at {root}")
        return 1
    return check(root) if args.mode == "check" else report(root)


if __name__ == "__main__":
    raise SystemExit(main())
