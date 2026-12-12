#!/usr/bin/env python3
"""Which gates a pull request can actually be held to (issue #6575).

Measured on the live board 2026-12-09: 30 open PRs, 29 with at least one failing check, and the red
is concentrated in a handful of gates (`guard` 26, `scope` 20, `check-pr-acceptance` 17,
`check-pr-closing` 15, `ci-images` 10, `linux / unit` 9). Two of the causes are structural:

- the acceptance proofs are bound to the live head (#2288, #3108, #3359), so every rebase reddens a
  lane whose code is unchanged;
- `make ci-unit` is one fail-fast roster of 79 gates, most of which measure repo-wide DERIVED
  artefacts - the registry, the trend matrix, the wiki index and graph, the fleet documents'
  asserted counts, the architecture census, the instruction-corpus budget. When another lane merges
  to main the denominator moves, and a lane cut from an older main reddens on a gate whose input it
  never touched.

So the roster is split in two:

  PR_LOCAL   a gate whose inputs are inside the lane's own diff (tests, hygiene, wiring, workflow
             shape, PR-body rules). Runs in every lane.
  AMBIENT    a gate that measures a repo-wide derived artefact another lane re-renders. Runs on the
             main lane always (`make ci-unit` unfiltered), and in a PR lane only when that lane's
             diff touches the files the gate reads.

The scope of an ambient gate is DERIVED, not hand-written: it is the set of repo paths that appear
as literals in the gate's recipe and in the scripts it runs. A lane that edits the trend matrix is
still checked by the trend gate; a lane that edits a test is not.

Commands:
  report                 print the tier census and each ambient gate's derived scope
  check                  static guard: exit 1 on an unclassified gate, a stale ambient entry, an
                         ambient gate with no derivable denominator, or wiring that no longer tiers
  run                    run the ambient set (this is `make main-freshness`)
  sequence --tier pr|main|all   print the gate sequence the tier selects
  pr-sequence --changed-from REF  the PR-lane sequence for the diff against REF

Stdlib plus the repo's own ci_unit roster; no third-party imports.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CI_UNIT = REPO / "scripts" / "ci_unit.py"
WORKFLOW = ".github/workflows/pipeline.yml"

#: Gates whose verdict is decidable from the lane's own diff. They run in every lane, PR or main.
PR_LOCAL: tuple[str, ...] = (
    "test-unit",
    "skills-validate",
    "check-wiring",
    "check-ci-discipline",
    "check-gh-json-fields",
    "check-secret-output",
    "check-docs",
    "check-file-hygiene",
    "check-conflict-markers",
    "check-pr-hygiene",
    "check-report-hygiene",
    "check-report-header",
    "check-proc-gate",
    "proc-gate-report",
    "check-issue-bodies",
    "check-agent-access",
    "check-pr-authors",
    "check-pr-closing",
    "check-pr-commit-checkboxes",
    "check-pr-base",
    "check-workflows",
    "check-module-names",
    "check-claim-reader",
    "check-scanner-images",
    "check-security-scan",
    "check-security-issues",
    "check-security-bumps",
    "check-security-bot",
    "check-actions",
    "check-renovate",
    "check-agent-skills",
    "check-gate-tiers",
    "check-dispatch-forms",
    "issue-bot-gates",
    "issue-bot-gates-check",
    "check-import-roots",
    "check-package-layers",
    "lane-scope-report",
    "check-lane-scope",
)

#: Gates that measure a repo-wide derived artefact. Their rationale is the reason a lane that did
#: not touch the artefact cannot be blamed for it.
AMBIENT: dict[str, str] = {
    "check-registry": "the vendored registry is re-rendered by the registry lane (#2701); a lane that edits no registry file cannot move it",
    "check-strata-models": "the strata model table is derived from the registry snapshot",
    "strata-stamp-report": "the strata build-stamp census reads the committed engine Dockerfiles (#6230)",
    "check-strata-build-stamp": "the build-stamp gate reads the committed engine Dockerfiles (#6230)",
    "check-quant-catalog": "the quant catalog is a snapshot of the Hub, re-synced by the registry lane",
    "check-trend-list-matrix": "the trend matrix is rendered from the committed trending snapshot (#2900)",
    "check-vram-scope-view": "the VRAM view is derived from the registry and the model table",
    "check-engine-skill-gap": "the engine skill gap is rendered from the registry and the engine list (#2902)",
    "check-context-policy": "the engine context policy is derived from the committed engine table (#244)",
    "check-engine-params": "the parameter table is derived from the registry snapshot and the engine list",
    "check-engine-skill-flags": "the launch-flag scan reads the committed engine Dockerfiles and skill files (#242)",
    "check-base-pins": "the base-image digest pins are re-fetched by the engine lane (#4984)",
    "check-engine-distro-refresh": "the generated engine Dockerfiles are re-rendered by the engine lane (#4984)",
    "check-engine-coverage": "the engine coverage census counts every registry row",
    "check-engine-source": "the engine source census reads every engine entry",
    "check-engine-capabilities": "the capability table is derived from the whole engine roster",
    "check-engine-docs": "the docs table must name every mapper engine (#3444): its denominator is the whole roster",
    "engine-headroom-report": "the per-cell disk floor is derived from every committed base image (#6341)",
    "check-engine-headroom": "the same derived floor, failed against every cell (#6341)",
    "check-engine-launchers": "the launcher census reads every generated engine launcher",
    "check-engine-pins-published": "asks GHCR which tags the fleet repin actually published; the live registry moves independently of this lane (#3051)",
    "check-model-links": "the model link census walks the whole registry and docs tree",
    "check-architecture-census": "the architecture census counts every make target and script in the repo",
    "fleet-sop-report": "the fleet SOP census reads the manifest, the Makefile and the docs tree (#6212)",
    "check-fleet-sop": "the fleet SOP gate reads the whole make roster (#6212)",
    "fleet-map-report": "the ownership map is derived from every lane, target and workflow (#6213)",
    "check-fleet-map": "the same derived census, failed against the tree (#6213)",
    "check-wiki-entities": "the fleet entity layer is rendered from the whole corpus (#6215)",
    "check-fleet-entity-pages": "the roster must point at every entity page (#6215)",
    "fleet-docs-freshness-report": "the fleet-document census counts every denominator in the repo (#6217)",
    "check-fleet-docs-freshness": "the fleet documents' asserted counts are compared against the tree (#6217)",
    "check-wiki-schema": "the 1,2xx-page wiki corpus is read against the schema and its baseline (#6193)",
    "check-wiki-graph": "the committed wiki graph and its orphan baseline are rebuilt from every note (#6186)",
    "check-wiki-index": "the wiki index is rendered from the whole corpus (#6194)",
    "check-agent-profiles": "the profile roster reads every agents/<profile> tree",
    "check-agent-profiles-ratchet": "the profile ratchet baseline moves when any profile changes",
    "check-agent-model": "the model pin is a fleet-wide identity check",
    "agents-budget-report": "the instruction-corpus census measures every instruction file (#6205)",
    "check-agents-budget": "the corpus budget and its grandfathered baseline (#6205)",
    "check-skill-code-parity": "the skill/code parity scan walks the whole agents tree",
    "check-portal-tags": "the identity tag set is a fleet-wide shape check (#6240)",
    "portal-tags-report": "the same census, printed (#6240)",
}

#: Paths that qualify as a denominator for scope derivation.
#: The families of committed artefact a gate can read. A gate's scope is derived from the path
#: literals in its recipe and in the scripts it runs, so the tier cannot rot into a hand-written list.
DENOMINATOR_RE = re.compile(
    r"\b(data|docs|agent-wiki|containers|engines|mk|\.github|agents|scripts|tests)/[A-Za-z0-9._/\-]+"
)
MAKE_FILES = ("Makefile",) + tuple("mk/" + p.name for p in sorted((REPO / "mk").glob("*.mk")))


def _sh(cmd: list[str]):
    return subprocess.run(cmd, cwd=str(REPO), capture_output=True, text=True)  # proc-allow: git diff read for the tier scope, tracked for issue #797


def gate_name(entry: str) -> str:
    """`make check-wiring REGISTRY=...` -> `check-wiring`."""
    parts = entry.split()
    return parts[1] if len(parts) > 1 else entry


def roster() -> list[str]:
    """The gate sequence `make ci-unit` runs, read from its entry point (issue #393 seam)."""
    text = CI_UNIT.read_text()
    start = text.index("MAKE_SEQUENCE")
    block = text[start:text.index("\n)", start)]
    return [m.strip().strip('"') for m in re.findall(r'"make [^\n]+"', block)]


def recipe_of(target: str) -> str:
    """The make recipe body of a target, across the mk/ includes."""
    for name in MAKE_FILES:
        path = REPO / name
        if not path.exists():
            continue
        text = path.read_text()
        m = re.search(r"^" + re.escape(target) + r":.*?\n((?:\t.*\n)+)", text, re.M)
        if m:
            return m.group(1)
    return ""


def scripts_in(recipe: str) -> list[str]:
    return sorted(set(re.findall(r"scripts/([A-Za-z0-9_]+\.py)", recipe)))


#: A gate may also read a family as a whole (`agent-wiki` rather than one file), so the family
#: roots count as scope too. `scripts` and `tests` are excluded at family level: a gate that only
#: reads code is judged by the exact paths it names, not by every lane that edits a script.
FAMILY_ROOTS = ("data", "docs", "agent-wiki", "containers", "engines", "mk", ".github", "agents")


def scope_of(target: str) -> set[str]:
    """The repo paths an ambient gate reads: recipe literals plus literals in its scripts."""
    recipe = recipe_of(target)
    text = recipe
    for script in scripts_in(recipe):
        path = REPO / "scripts" / script
        if path.exists():
            text += path.read_text()
    paths = {m.group(0) for m in DENOMINATOR_RE.finditer(text)}
    #: A gate that reads `data/models.json` is a gate about the `data` family: a lane that moves
    # any committed artefact in that family has to answer to it.
    paths.update(p.split("/")[0] for p in list(paths) if p.split("/")[0] in FAMILY_ROOTS)
    return {p.rstrip("*") for p in paths if p}


def changed_files(base: str) -> set[str]:
    out = _sh(["git", "diff", "--name-only", f"{base}..HEAD"])
    if out.returncode != 0:
        return set()
    return {line.strip() for line in out.stdout.splitlines() if line.strip()}


def intersects(scope: set[str], changed: set[str]) -> bool:
    """A gate runs in a lane when the lane touches the artefact the gate measures, or the gate's own script."""
    for path in changed:
        for entry in scope:
            if "/" not in entry:
                if path.startswith(entry + "/"):
                    return True
            elif path == entry or path.startswith(entry) or entry.startswith(path):
                return True
    return False


def sequence(tier: str, changed: set[str] | None = None) -> list[str]:
    """The gate sequence a lane runs. `main`/`all` is the full roster."""
    if tier in ("main", "all"):
        return roster()
    out: list[str] = []
    for entry in roster():
        gate = gate_name(entry)
        if gate in PR_LOCAL:
            out.append(entry)
        elif gate in AMBIENT and changed is not None and intersects(scope_of(gate), changed):
            out.append(entry)
    return out


def findings() -> list[str]:
    problems: list[str] = []
    gates = [gate_name(e) for e in roster()]
    for gate in gates:
        if gate not in PR_LOCAL and gate not in AMBIENT:
            problems.append(f"UNCLASSIFIED: {gate} is in the ci-unit roster but in neither tier")
    for gate in AMBIENT:
        if gate not in gates:
            problems.append(f"STALE: {gate} is classified ambient but is no longer in the roster")
        if not scope_of(gate):
            problems.append(f"NO-SCOPE: {gate} is ambient but no repo path can be derived from its recipe")
    workflow = (REPO / WORKFLOW).read_text() if (REPO / WORKFLOW).exists() else ""
    if "GATE_TIER" not in workflow:
        problems.append(f"UNWIRED: {WORKFLOW} does not pass GATE_TIER to the unit lane")
    make_text = "".join((REPO / f).read_text() for f in MAKE_FILES if (REPO / f).exists())
    if "GATE_TIER" not in make_text:
        problems.append("UNWIRED: `make ci-unit` does not honour GATE_TIER")
    if not recipe_of("main-freshness"):
        problems.append("MISSING: `make main-freshness` does not exist, so the ambient set has no home")
    return problems


def run_ambient() -> int:
    """`make main-freshness`: run every ambient gate, fail-fast, name the failing one."""
    seq = [e for e in roster() if gate_name(e) in AMBIENT]
    make = os.environ.get("MAKE") or "make"
    for i, entry in enumerate(seq, 1):
        rc = subprocess.run([make, *entry.split()[1:]], cwd=str(REPO)).returncode  # proc-allow: the ambient battery mirrors ci_unit.py, tracked for issue #797
        if rc != 0:
            print(f"[main-freshness] FAILED step {i}/{len(seq)}: {entry} (rc={rc})", file=sys.stderr)
            return rc
    print(f"[main-freshness] OK - {len(seq)} ambient gates green")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Gate tiers for the CI lanes (issue #6575).")
    ap.add_argument("command", choices=("report", "check", "run", "sequence", "pr-sequence"))
    ap.add_argument("--tier", default="all", choices=("pr", "main", "all"))
    ap.add_argument("--changed-from", default=None, help="base ref for the PR diff (default: origin/main)")
    a = ap.parse_args(argv)

    if a.command == "report":
        gates = [gate_name(e) for e in roster()]
        ambient = [g for g in gates if g in AMBIENT]
        print(f"[gate-tiers] {len(gates)} gates in the ci-unit roster: "
              f"{len(gates) - len(ambient)} PR-local, {len(ambient)} ambient")
        for gate in ambient:
            scope = sorted(scope_of(gate))
            print(f"  ambient {gate}: {', '.join(scope[:6])}{' ...' if len(scope) > 6 else ''}")
        return 0

    if a.command == "check":
        problems = findings()
        if problems:
            print(f"[check-gate-tiers] FAIL - {len(problems)} finding(s)")
            for p in problems:
                print(f"  {p}")
            return 1
        print(f"[check-gate-tiers] OK - {len(roster())} gates classified, "
              f"{len(AMBIENT)} ambient, the tier is wired in the unit lane")
        return 0

    if a.command == "run":
        return run_ambient()

    if a.command == "sequence":
        for entry in sequence(a.tier):
            print(entry)
        return 0

    base = a.changed_from or "origin/main"
    seq = sequence("pr", changed_files(base))
    for entry in seq:
        print(entry)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
