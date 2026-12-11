#!/usr/bin/env python3
"""Engine install-string dependency pins, inventoried for the scan (issue #1282).

The security pipeline's contract is "is anything in this tree known-vulnerable", but the tree's
most security-sensitive artifacts — the engine cells whose install strings pin the runtime
(`torch==2.14.0`, `litert-lm==0.19.0`, `ziglang==0.17.0`, `--index-url <whl index>`) — are JSON
strings, which no scanner parses as a dependency declaration. A vulnerable or silently-unsatisfiable
engine pin never touches trivy/syft, so the daily "0 findings" is true only of `tools/`.

This module closes that gap: at `make sbom` / `make engine-pins` time it walks
`containers/engines/params/*.json`, extracts the Exact-version pins a cell actually installs (from
its committed `variants[*].install` lines, never a rationalised "all of unpinned install" blob),
and writes a requirements-shaped artifact the SAME Trivy/Syft pass runs over. A known-bad engine
pin then reports with the same verdict/issue path as a `tools/` finding.

Commands (driven by make, never by hand):

    inventory    write security-reports/engine-pins/requirements.txt + manifest.json   make engine-pins
    check        fail when an engine install line is unclassified (neither an exact
                 `==` pin in the inventory nor a tracked declaration), when no pins
                 are inventoried, when an engine install pin is dropped, or (when the
                 SBOM exists) an inventoried pin is absent from sbom.cdx.json
                                                                            make check-security-scan
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
#: `python3 scripts/engine_pins.py` puts scripts/ on sys.path, not the repo root — so a sibling
#: `scripts.proc` import needs the repo root inserted (same bootstrap as check_pr_acceptance.py).
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

#: The ONE subprocess seam (issue #797): the `git rev-parse HEAD` probe goes through scripts.proc,
#: never a bare direct call site (check-proc-gate reds one in scripts/).
from scripts.proc import run_ok  # noqa: E402

PARAMS = REPO / "containers" / "engines" / "params"
REPORTS = REPO / "security-reports"
#: Git-tracked declarations for install lines that cannot carry an exact == pin (#3268).
DECLARATIONS = REPO / "containers" / "engines" / "pin_exceptions.json"
#: A pip/uv install of a pinned package: `name==version` where name is a sane distribution token.
PIN = re.compile(r"(?P<pin>(?<![\w-])[A-Za-z0-9_.-]+==[A-Za-z0-9_.\-*]+)")
#: Every `--index-url <url>` a cell pins its install to.
INDEX_URL = re.compile(r"--index-url\s+(\S+)")
#: An "install" line is one that actually invokes pip/uv to install — a pinned `==` package,
#: a `-r` requirements file, an editable local source build, or an index-url/no-deps variant.
#: Detection is on the installer command in the line, never on whole-line substrings (issue
#: #3494): a `cd /opt/... &&` or env-assignment prefix does not turn a real installer into a
#: non-install build line. Git clones, cmake steps and `pip list` carry no installer command
#: and are excluded by this same rule.
_INSTALLER = re.compile(r"(?:\bpip\b|\buv\b).*?(?:install|--index-url|--no-deps)")


def is_installer_line(line: str) -> bool:
    """True when the line runs a pip/uv installer, whatever its prefix (#3494).

    The old whole-line `_EBUILD_SKIP` substring filter dropped real installers that
    happened to contain `cd /opt`, `-e '` or `-c /tmp`, so the classified denominator
    silently lost 6 of 27 lines. One detector serves both the inventory and the
    coverage assertion, so a line cannot be inventoried yet invisible to the gate.
    """
    return bool(_INSTALLER.search(line))


def _install_lines(params: dict) -> list[tuple[str, str, str]]:
    """(variant_id, pin, install_line) for every pinned install line in a params file."""
    out: list[tuple[str, str, str]] = []
    for variant_id, variant in (params.get("variants") or {}).items():
        if not isinstance(variant, dict):
            continue
        for line in variant.get("install") or []:
            if not isinstance(line, str):
                continue
            if not is_installer_line(line):
                continue
            m = PIN.search(line)
            if m:
                out.append((variant_id, m.group("pin"), line))
    return out


def inventory_params(path: Path) -> list[dict]:
    """The Exact-version engine pins a params file names, as inventoried records."""
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for variant_id, pin, line in _install_lines(data):
        im = INDEX_URL.search(line)
        idx = im.group(1) if im else ""
        name, _, version = pin.partition("==")
        try:
            source = str(path.relative_to(REPO))
        except ValueError:
            source = str(path)
        rows.append({
            "package": name,
            "version": version,
            "pin": pin,
            "index_url": idx,
            "source": source,
            "variant": variant_id,
        })
    return rows


def head_sha() -> str:
    try:
        res = run_ok(["git", "rev-parse", "HEAD"], cwd=str(REPO), timeout=10)
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except Exception:
        pass
    return "(local)"


def inventory() -> list[dict]:
    """Walk every committed params file and return all inventoried pins, sorted."""
    rows: list[dict] = []
    if PARAMS.is_dir():
        for p in sorted(PARAMS.glob("*.json")):
            rows.extend(inventory_params(p))
    rows.sort(key=lambda r: (r["source"], r["variant"], r["package"], r["version"]))
    return rows


def _source(path: Path) -> str:
    try:
        return str(path.relative_to(REPO))
    except ValueError:
        return str(path)


def installer_lines() -> list[dict]:
    """Every pip/uv installer line in params, pinned or not (issues #3268, #3494).

    Uses the same `is_installer_line()` detector as `inventory_params` — plus the
    uncovered lines: ranges, bare wheels, `-r requirements`, local source builds. A
    `cd /opt/... &&` or env-assignment prefix does not hide a real installer from this
    surface; the subset assertion sees the same lines the inventory was built from.
    """
    out: list[dict] = []
    if not PARAMS.is_dir():
        return out
    for path in sorted(PARAMS.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for variant_id, variant in (data.get("variants") or {}).items():
            if not isinstance(variant, dict):
                continue
            for line in variant.get("install") or []:
                if not isinstance(line, str) or not is_installer_line(line):
                    continue
                m = PIN.search(line)
                out.append({"source": _source(path), "variant": variant_id,
                            "line": line, "pin": m.group("pin") if m else ""})
    return out


def load_declarations(path: Path | None = None) -> tuple[set[tuple[str, str, str]], str]:
    """(source, variant, line) keys declared out of the exact-pin inventory, or an error.

    A missing/unreadable/malformed declaration file is a gate failure, never an empty
    allowlist that would silently pass. Stale declarations are harmless under a subset
    check; duplicates are rejected because they hide two different reasons/owners.
    """
    path = path or DECLARATIONS
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return set(), f"cannot read declaration file {path}: {exc}"
    rows = doc.get("exceptions") if isinstance(doc, dict) else None
    if not isinstance(rows, list):
        return set(), f"{path} has no 'exceptions' list"
    keys: set[tuple[str, str, str]] = set()
    required = ("source", "variant", "line", "reason", "owner")
    for row in rows:
        if not isinstance(row, dict) or any(
            not isinstance(row.get(field), str) or not row[field].strip() for field in required
        ):
            return set(), (f"{path} has a declaration missing one of "
                           "'source'/'variant'/'line'/'reason'/'owner'")
        keys.add((row["source"], row["variant"], row["line"]))
    if len(keys) != len(rows):
        return set(), f"{path} has duplicate declarations"
    return keys, ""


def write_inventory(reports: Path = REPORTS) -> int:
    """Write the requirements-shaped artifact and the sha-bound manifest."""
    rows = inventory()
    manifest = {"head_sha": head_sha(), "count": len(rows), "pins": rows}
    (reports / "engine-pins").mkdir(parents=True, exist_ok=True)
    req = []
    for r in rows:
        idx = f" --index-url {r['index_url']}" if r["index_url"] else ""
        req.append(f"{r['pin']}  # {r['source']}/{r['variant']}{idx}")
    (reports / "engine-pins" / "requirements.txt").write_text(
        "\n".join(req) + ("\n" if req else ""), encoding="utf-8")
    (reports / "engine-pins" / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"[engine-pins] {len(rows)} pinned engine dep(s) inventoried "
          f"(@ {manifest['head_sha']}) -> security-reports/engine-pins/")
    return 0


#: A wheel fetched from a GitHub release URL: no `==` pin, so it is declared instead (issue #6544).
_RELEASE_URL_WHEEL = re.compile(r"https://github\.com/[^\s]+/releases/download/[^\s]+\.whl\b")
RELEASE_URL_REASON = ("A wheel fetched from a GitHub release URL; its distribution/version is resolved "
                      "by the URL at image build time, not pinned with ==")


def _is_release_url_wheel(line: str) -> bool:
    return is_installer_line(line) and not PIN.search(line) and bool(_RELEASE_URL_WHEEL.search(line))


def declare_release_url_wheels(engine: str, path: Path | None = None,
                              repo: Path | None = None) -> list[str]:
    """Keep the declaration of every release-URL wheel line of `engine` in step with its params.

    A bump that moves the URL leaves the old line declared and the new one not, which fails the
    classification gate with 'undeclared unpinned lines' (issue #6544). For each cell of the engine:
    a declared release-URL line the params no longer carry is rewritten to the new line (owner and
    reason preserved); a new line with no record to rewrite gets one with the standard reason.
    Returns the lines it wrote. Idempotent: a second run changes nothing.
    """
    repo = repo or REPO
    path = path or repo / "containers" / "engines" / "pin_exceptions.json"
    source = f"containers/engines/params/{engine}.json"
    if not (repo / source).is_file() or not path.is_file():
        return []  # nothing to declare for an engine with no frozen params
    doc = json.loads(path.read_text(encoding="utf-8"))
    rows: list[dict] = doc["exceptions"]
    params = json.loads((repo / source).read_text(encoding="utf-8"))
    written: list[str] = []
    removed = False
    for variant_id, variant in (params.get("variants") or {}).items():
        if not isinstance(variant, dict):
            continue
        current = [ln for ln in variant.get("install") or []
                   if isinstance(ln, str) and _is_release_url_wheel(ln)]
        cell = [r for r in rows if r["source"] == source and r["variant"] == variant_id]
        have = {r["line"] for r in cell}
        stale = [r for r in cell if _is_release_url_wheel(r["line"]) and r["line"] not in current]
        for line in current:
            if line in have:
                continue
            if stale:
                stale.pop(0)["line"] = line
            else:
                rows.append({"line": line, "owner": f"{engine}/{variant_id} image",
                             "reason": RELEASE_URL_REASON, "source": source, "variant": variant_id})
            written.append(line)
        for r in stale:  # a declared line the engine no longer installs
            rows.remove(r)
            removed = True
    if written or removed:
        path.write_text(json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                        encoding="utf-8")
    return written


def check() -> int:
    """Fail when any engine install line is unclassified, when no pins are inventoried,
    when an engine install pin is dropped, or (when the SBOM exists) when an inventoried
    pin is absent from it.

    Coverage assertion (issue #3268), a subset and never list equality:
        installer_lines ⊆ (inventoried exact pins ∪ tracked declarations)
    """
    problems: list[str] = []
    rows = inventory()
    if not rows:
        problems.append("no engine install-string pins inventoried — the engine runtime deps are "
                        "a scan blind spot; a params install line carries no `name==version` pin")
    lines = installer_lines()
    declared, decl_error = load_declarations()
    if decl_error:
        problems.append(decl_error)
    inv_keys = {(r["source"], r["variant"], r["pin"]) for r in rows}
    classified = 0
    declared_used = 0
    for item in lines:
        key = ((item["source"], item["variant"], item["pin"]) if item["pin"]
               else (item["source"], item["variant"], item["line"]))
        if key in inv_keys:
            classified += 1
        elif key in declared:
            classified += 1
            declared_used += 1
        else:
            problems.append(
                f"unclassified engine install line {item['source']}/{item['variant']}: "
                f"{item['line']} — add an exact == pin or declare this cell, line, "
                f"reason and owning image in {_source(DECLARATIONS)}")
    # The SBOM is the artifact trivy/grype match: when it exists, every inventoried package must be in it.
    sbom = REPORTS / "sbom.cdx.json"
    if sbom.is_file():
        try:
            doc = json.loads(sbom.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            doc = {}
        comps = set()
        for c in doc.get("components") or []:
            purl = c.get("purl") or ""
            m = re.match(r"pkg:pypi/([^@]+)", purl) if purl.startswith("pkg:pypi/") else None
            if m:
                comps.add(m.group(1))
        if not comps:
            problems.append(f"{sbom.name} has no pkg:pypi components — the engine-pin coverage "
                            "cannot be verified")
        for r in rows:
            if r["package"] not in comps:
                problems.append(f"engine pin {r['package']}=={r['version']} "
                                f"({r['source']}/{r['variant']}) is absent from {sbom.name} — the "
                                "SBOM does not cover the engine runtime deps")
    # The committed artifact (if present) must match what the tree would inventory.
    manifest = REPORTS / "engine-pins" / "manifest.json"
    if manifest.is_file():
        try:
            rec = json.loads(manifest.read_text(encoding="utf-8"))
            if {r["pin"] for r in rec.get("pins") or []} != {r["pin"] for r in rows}:
                problems.append("security-reports/engine-pins/manifest.json is stale — run "
                                "`make engine-pins`")
        except json.JSONDecodeError:
            problems.append("security-reports/engine-pins/manifest.json does not parse")
    if problems:
        print(f"[engine-pins] {len(problems)} problem(s):")
        for p in problems:
            print(f"  - {p}")
        return 1
    print(f"[engine-pins] OK: {len(rows)} engine pin(s) inventoried and (where scanned) in the SBOM; "
          f"{classified}/{len(lines)} install line(s) classified "
          f"({len(lines) - declared_used} exact pin(s) + {declared_used} declared exception(s))")
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=("inventory", "check"))
    args = ap.parse_args(argv)
    return write_inventory() if args.command == "inventory" else check()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
