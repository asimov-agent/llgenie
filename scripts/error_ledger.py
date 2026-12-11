#!/usr/bin/env python3
"""The error ledger: recurring refactoring mistakes, kept as data (issue #6551).

A mistake this repository makes is usually fixed in the lane that noticed it and then forgotten.
`data/error-ledger.json` is where the pattern itself lives: the gate that caught it, the symptom,
the root cause, the guard that now prevents it, and whether it is still open. Karpathy's wiki
rule applies - knowledge is compiled once and kept current, so the next lane reads the ledger
instead of rediscovering the defect.

Two commands, following the report/checked pair contract of the other wiki stages (issue #6193):

  report   prints the census and every row, exits 0
  check    exits 1 on a row missing a field, a status outside {resolved, open}, a guard that
           names a make target the Makefile does not define, an open row past the grace window,
           or a row the entity page does not carry

Stdlib only: `ci-unit` runs it on a bare host.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LEDGER = REPO / "data" / "error-ledger.json"
PAGE = REPO / "agent-wiki" / "entities" / "error-ledger.md"
GRACE_DAYS = 14
REQUIRED = ("id", "gate", "symptom", "root_cause", "guard", "status", "observed")
STATUSES = {"resolved", "open"}


def load() -> list[dict]:
    if not LEDGER.exists():
        return []
    try:
        rows = json.loads(LEDGER.read_text())
    except json.JSONDecodeError as exc:
        return [{"id": "<unreadable>", "gate": "-", "symptom": f"data/error-ledger.json is not valid JSON: {exc}",
                "root_cause": "-", "guard": "-", "status": "open", "observed": date.today().isoformat()}]
    return rows if isinstance(rows, list) else []


def make_targets() -> set[str]:
    """The targets the Makefile actually defines (the same source `make -qp` sees)."""
    targets: set[str] = set()
    for mk in sorted((REPO / "mk").glob("*.mk")) + [REPO / "Makefile"]:
        for line in mk.read_text(errors="replace").splitlines():
            m = re.match(r"^([A-Za-z0-9_-]+):", line)
            if m:
                targets.add(m.group(1))
    return targets


def problems(rows: list[dict], targets: set[str]) -> list[str]:
    findings: list[str] = []
    page = PAGE.read_text(errors="replace") if PAGE.exists() else ""
    for row in rows:
        rid = row.get("id", "<no id>")
        for field in REQUIRED:
            if not row.get(field):
                findings.append(f"{rid}: missing field '{field}'")
        if row.get("status") not in STATUSES:
            findings.append(f"{rid}: status '{row.get('status')}' is not one of {sorted(STATUSES)}")
        guard = row.get("guard", "")
        if guard and guard not in targets:
            findings.append(f"{rid}: guard 'make {guard}' is not a target the Makefile defines")
        if row.get("status") == "open":
            try:
                observed = datetime.fromisoformat(row["observed"]).date()
            except (ValueError, KeyError):
                findings.append(f"{rid}: observed date is not YYYY-MM-DD")
            else:
                age = (date.today() - observed).days
                if age > GRACE_DAYS:
                    findings.append(f"{rid}: still open {age} days after it was observed (grace {GRACE_DAYS})")
        if PAGE.exists() and rid not in page:
            findings.append(f"{rid}: the entity page agent-wiki/entities/error-ledger.md does not carry this row")
    return findings


def report() -> int:
    rows = load()
    open_rows = [r for r in rows if r.get("status") == "open"]
    print(f"[error-ledger] {len(rows)} row(s): {len(rows) - len(open_rows)} resolved, {len(open_rows)} open")
    for row in rows:
        print(f"  {row.get('id', '<no id>')} [{row.get('status', '?')}] gate={row.get('gate', '-')}"
              f" guard=make {row.get('guard', '-')}")
        print(f"    symptom: {row.get('symptom', '-')}")
        print(f"    cause:   {row.get('root_cause', '-')}")
    if open_rows:
        print(f"[error-ledger] open rows need a guard or a fix: {', '.join(r.get('id', '') for r in open_rows)}")
    return 0


def check() -> int:
    rows = load()
    findings = problems(rows, make_targets())
    if findings:
        print(f"[error-ledger] ERROR: {len(findings)} finding(s) in data/error-ledger.json")
        for finding in findings:
            print(f"  - {finding}")
        return 1
    print(f"[error-ledger] OK - {len(rows)} row(s), every guard names a defined target, nothing past the grace window")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=("report", "check"))
    args = ap.parse_args()
    return report() if args.mode == "report" else check()


if __name__ == "__main__":
    sys.exit(main())
