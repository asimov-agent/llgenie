#!/usr/bin/env python3
"""`make ci-unit` as a scripts/ entry point (issue #2675, #800 criterion 5).

The 51-line `$(MAKE)` recipe of the `ci-unit` target (mk/ci.mk at the PR base
origin/main@dcfb96b7df) moves here unchanged, as an ordered sequence of `make ...`
command strings: same sub-targets, same order, same fail-fast, same exit code. The
thin target recipe (`@python3 scripts/ci_unit.py`) keeps the `bash-check` prerequisite,
the `##` help line and the target declaration in place — no inventory delta.

Each entry runs through the make binary make itself sets (`MAKE` env, fallback `make`),
so CI flags in `MAKEFLAGS` reach the sub-targets exactly as `$(MAKE)` did.

scripts/issue_bot_gates.py and scripts/check_wiring.py read the gate roster FROM this
file (the #393 aggregator-seam extended to entry points: a recipe that names an entry
point inherits the `make <target>` sequence the entry point executes), which keeps the
#475 gate classification and the CI target closure green across the move.
tests/test_ci_unit_stage.py pins the exact 51 entries and order byte-for-byte against
the base capture recorded in the PR body and this docstring.
"""
from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

#: Byte-parity with the 51 `$(MAKE)` recipe lines of `ci-unit` at origin/main@dcfb96b7df,
#: plus the documented additions since that capture (each carries an inline comment naming
#: its issue): `make check-ci-discipline` (issue #2701), after `make check-wiring`;
#: `make check-gh-json-fields` (issue #515), after `make check-ci-discipline`;
#: `make check-engine-docs` (issue #3444), after `make check-engine-capabilities`;
#: `make check-agent-access` (issue #2923), after `make check-issue-bodies`;
#: `make check-conflict-markers` (issue #5040), after `make check-file-hygiene`;
#: `make check-context-policy` (issue #244), after `make check-engine-skill-gap`;
#: `make check-wiki-schema` (issue #6193), after `make check-docs`.
#: `make portal-tags-report` and `make check-portal-tags` (issue #6240), after
#: `make check-agent-model`;
#: `make fleet-sop-report` and `make check-fleet-sop` (issue #6212), after
#: `make check-architecture-census`.
#: `make agents-budget-report` and `make check-agents-budget` (issue #6205), after
#: `make check-agent-profiles-ratchet`.
#: `make strata-stamp-report` and `make check-strata-build-stamp` (issue #6230), after
#: `make check-strata-models`.
MAKE_SEQUENCE: tuple[str, ...] = (
    "make test-unit",
    "make skills-validate",
    "make check-registry",
    "make check-strata-models",
    "make strata-stamp-report",  # added by issue #6230 (the strata build-stamp census)
    "make check-strata-build-stamp",  # added by issue #6230 (the build-stamp gate)
    "make check-quant-catalog",
    "make check-trend-list-matrix",
    "make check-vram-scope-view",
    "make skills-validate REGISTRY=data/models.json UNSUPPORTED=data/unsupported-engines.json",
    "make check-engine-skill-gap",
    "make check-context-policy",  # added by issue #244 (the engine context policy gate)
    "make check-engine-params",
    "make check-engine-skill-flags",  # issue #242: a documented launch flag the params never emit
    "make check-base-pins",  # added by issue #4984 (base-image digest pins)
    "make check-engine-distro-refresh",  # issue #4984: an inherited base must refresh its distro
    "make check-engine-coverage",
    "make check-engine-source",
    "make check-engine-capabilities",
    "make check-engine-docs",  # added by issue #3444 (docs table must name every mapper engine)
    "make engine-headroom-report",  # added by issue #6341 (the derived disk floor of every producer cell)
    "make check-engine-headroom",  # added by issue #6341 (a cell with no base image cannot derive a floor)
    "make check-engine-launchers",
    "make check-engine-pins-published",
    "make check-model-links",
    "make check-wiring",
    "make check-ci-discipline",  # added by issue #2701 (ci-discipline gate)
    "make check-gh-json-fields",  # added by issue #515 (gh --json field guard), after check-ci-discipline
    "make check-gate-tiers",  # added by issue #6575 (the PR/main gate tier guard)
    "make check-secret-output",
    "make check-docs",
    "make check-wiki-schema",  # added by issue #6193 (the agent-wiki page contract)
    "make check-wiki-graph",  # issue #6186: the agent-wiki graph must stay connected and its committed artifact current
    "make check-wiki-index",  # added by issue #6194 (the wiki index and log must match the corpus)
    "make check-wiki-lookup",  # added by issue #6572 (the corpus must answer a query, from the checkout it runs in)
    "make check-file-hygiene",
    "make check-conflict-markers",  # issue #5040: a squash must not leave a conflict marker in a tracked file
    "make check-architecture-census",
    "make fleet-sop-report",  # added by issue #6212 (the fleet SOP census; prints, never fails)
    "make check-fleet-sop",  # added by issue #6212 (the fleet SOP gate)
    "make fleet-map-report",  # added by issue #6213 (the derived ownership map; prints, never fails)
    "make check-fleet-map",  # added by issue #6213 (the derived ownership map gate)
    "make check-wiki-entities",  # added by issue #6215 (the fleet entity layer)
    "make check-fleet-entity-pages",  # added by issue #6215 (the roster must point at the pages)
    "make fleet-docs-freshness-report",  # added by issue #6217 (the fleet-doc census; prints, never fails)
    "make check-fleet-docs-freshness",  # added by issue #6217 (the fleet-doc freshness gate)
    "make lane-scope-report",  # added by issue #6563 (the lane-scope census; prints, never fails)
    "make check-lane-scope",  # added by issue #6563 (a lane must not commit its own scratch)
    "make check-dispatch-forms",
    "make check-pr-hygiene",
    "make check-report-hygiene",
    "make check-report-header",
    "make check-proc-gate",
    "make proc-gate-report",
    "make check-issue-bodies",
    "make check-agent-access",
    "make check-skill-code-parity",
    "make check-pr-authors",
    "make check-pr-closing",
    "make check-pr-commit-checkboxes",
    "make check-pr-base",
    "make check-workflows",
    "make check-module-names",
    "make check-claim-reader",
    "make check-scanner-images",
    "make check-security-scan",
    "make check-security-issues",
    "make check-security-bumps",
    "make check-security-bot",
    "make check-actions",
    "make check-renovate",
    "make check-agent-skills",
    "make check-agent-profiles",
    "make check-agent-model",
    "make portal-tags-report",  # added by issue #6240 (the identity tag set, printed)
    "make check-portal-tags",  # added by issue #6240 (the Portal accepts the request shape)
    "make issue-bot-gates",
    "make issue-bot-gates-check",
    "make check-import-roots",
    "make check-package-layers",
    "make check-agent-profiles-ratchet",
    "make agents-budget-report",  # added by issue #6205 (the corpus census, printed)
    "make check-agents-budget",  # added by issue #6205 (the instruction-corpus budget)
)


def sequence_targets() -> list[str]:
    """Sub-target names in execution order (what the gate-classification consumers read)."""
    return [entry.split()[1] for entry in MAKE_SEQUENCE]


def planned_commands(make_bin: str | None = None, sequence: tuple[str, ...] | None = None) -> list[list[str]]:
    make = make_bin or os.environ.get("MAKE") or "make"
    return [[make, *shlex.split(entry)[1:]] for entry in (sequence or MAKE_SEQUENCE)]


def tier_sequence(tier: str) -> tuple[str, ...]:
    """The gates a lane runs (issue #6575).

    `main`/`all` is the full roster. `pr` is the PR-local gates plus the ambient gates whose derived
    scope the lane's diff touches; the classification itself lives in scripts/gate_tiers.py and is
    read through that module's own entry point, so this file gains no new import root (issue #796).
    If the classifier cannot run, the lane runs the FULL roster: the fallback is the stricter side,
    never a silent skip.
    """
    if tier not in ("pr",):
        return MAKE_SEQUENCE
    tier_cmd = [sys.executable, str(REPO / "scripts" / "gate_tiers.py"), "pr-sequence",
                "--changed-from", os.environ.get("PR_BASE", "origin/main")]
    out = subprocess.run(tier_cmd, capture_output=True, text=True, cwd=str(REPO))  # proc-allow: the tier selector is this battery's own seam, tracked for issue #797
    if out.returncode != 0:
        print(f"[ci_unit] the tier classifier failed (rc={out.returncode}); running the full roster",
              file=sys.stderr)
        return MAKE_SEQUENCE
    return tuple(line.strip() for line in out.stdout.splitlines() if line.strip())


def run(make_bin: str | None = None, dry: bool = False, cwd: str | None = None,
        tier: str = "all") -> int:
    """Run the sequence sequentially, fail-fast, preserving the failing step's exit code."""
    workdir = str(cwd or REPO)
    sequence = tier_sequence(tier)
    total = len(sequence)
    for i, argv in enumerate(planned_commands(make_bin, sequence), 1):
        if dry:
            print(" ".join(argv))
            continue
        rc = subprocess.run(argv, cwd=workdir).returncode  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
        if rc != 0:
            print(f"[ci_unit] FAILED step {i}/{total}: {sequence[i - 1]} (rc={rc})",
                  file=sys.stderr)
            return rc
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run the ci-unit gate sequence (issue #2675).")
    ap.add_argument("--dry-run", action="store_true", help="print the planned make commands only")
    ap.add_argument("--make", default=None, help="make binary to run (default: $MAKE or `make`)")
    ap.add_argument("--cwd", default=None, help="working directory for the sub-makes (default: repo root)")
    ap.add_argument("--tier", default=os.environ.get("GATE_TIER", "all"),
                    choices=("pr", "main", "all"),
                    help="which gates to run: `pr` is the lane's own gates plus the ambient gates its diff touches (issue #6575)")
    a = ap.parse_args(argv)
    return run(make_bin=a.make, dry=a.dry_run, cwd=a.cwd, tier=a.tier)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
