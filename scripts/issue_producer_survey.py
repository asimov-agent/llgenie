"""Survey every issue producer's dedupe key (issue #6549).

A producer that keys its issue marker on something that changes with every scan - a run id, a
`generated_utc`, a date stamp, a head sha, a drift fingerprint - files a NEW issue every time it runs. That
is the storm shape issue #2600 was written to stop: one retirement scan wrote 27 issues, #6516-#6542, each
naming one run. A producer keyed on a CLASS (a failing step, a runner label, an engine, a finding key)
recognises its own work and stays quiet.

`report` prints the census and never fails. `check` fails RED when a producer keys on a per-scan value and
is not listed in `data/issue-producer-baseline.json`: the debt predating this gate is grandfathered, the
number only falls, and a new storm cannot be introduced silently. Every baselined producer is supposed to
carry the follow-up issue that will move it onto `scripts/issue_batch.py`.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import issue_body  # noqa: E402  (the one issue shape, #745)

REPO = Path(__file__).resolve().parent.parent
BASELINE = REPO / "data" / "issue-producer-baseline.json"

#: A marker token that changes every time the leg runs.
SCAN_VALUE_RE = re.compile(r"\{(run|run_id|runid|utc|generated_utc|date|stamp|sha|head|fingerprint)\}", re.I)
#: The umbrella a per-scan producer must route its rows through.
UMBRELLA = "issue_batch"

#: A marker defined as a constant, and a marker expression passed to `render(marker=...)`.
MARKER_ASSIGN_RE = re.compile(r"^\s*([A-Z_]*MARKER[A-Z_]*)\s*=\s*f?\"([^\"]+)\"", re.M)
MARKER_CALL_RE = re.compile(r"marker=(f?\"[^\"]+\"|[A-Za-z_][A-Za-z0-9_]*\([^)\n]*\))")


def marker_templates(rel: str) -> list[str]:
    """Every marker template a producer can put in an issue body, as written."""
    text = (REPO / rel).read_text(encoding="utf-8")
    templates = [m.group(2) for m in MARKER_ASSIGN_RE.finditer(text)]
    for match in MARKER_CALL_RE.finditer(text):
        expr = match.group(1).strip()
        if "{" in expr:
            templates.append(expr)
    return [t for t in templates if "<!--" in t]


def per_scan_keys(rel: str) -> list[str]:
    return sorted({t for t in marker_templates(rel) if SCAN_VALUE_RE.search(t)})


def uses_umbrella(rel: str) -> bool:
    text = (REPO / rel).read_text(encoding="utf-8")
    return UMBRELLA in text or "file_batch" in text


def baseline() -> dict[str, str]:
    try:
        return json.loads(BASELINE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def survey() -> list[dict]:
    known = baseline()
    rows = []
    for rel, fn in issue_body.PRODUCERS:
        keys = per_scan_keys(rel)
        rows.append({
            "producer": rel,
            "function": fn,
            "shape": "per-scan" if keys else "per-class",
            "keys": keys[:2],
            "umbrella": uses_umbrella(rel),
            "baselined": rel in known,
            "follow_up": known.get(rel, ""),
        })
    return rows


def findings(rows: list[dict]) -> list[str]:
    out = []
    for row in rows:
        if row["shape"] == "per-scan" and not row["umbrella"] and not row["baselined"]:
            out.append(f"{row['producer']}: its marker keys on a per-scan value {row['keys']}, so every run "
                       f"files a new issue; route the rows through scripts/issue_batch.py::file_batch or "
                       f"baseline the debt in data/issue-producer-baseline.json with a follow-up issue "
                       f"(issue #6549)")
        if row["shape"] == "per-scan" and row["baselined"] and row["umbrella"]:
            out.append(f"{row['producer']}: routes through the umbrella but is still listed as debt in "
                       f"data/issue-producer-baseline.json - the baselined count only falls (issue #6549)")
    return out


def report(root: Path = REPO) -> int:
    rows = survey()
    for row in rows:
        tail = ", umbrella" if row["umbrella"] else ""
        tail += f", baselined -> {row['follow_up']}" if row["follow_up"] else ""
        print(f"[issue-survey] {row['producer']} ({row['function']}): {row['shape']}{tail}")
    print(f"[issue-survey] {sum(1 for r in rows if r['shape'] == 'per-scan')} per-scan, "
          f"{sum(1 for r in rows if r['shape'] == 'per-class')} per-class")
    return 0


def check(root: Path = REPO) -> int:
    found = findings(survey())
    if found:
        print(f"[issue-survey] {len(found)} problem(s):")
        for item in found:
            print(f"  - {item}")
        return 1
    print("[issue-survey] OK - no new per-scan producer; the baselined debt is unchanged")
    return 0


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("check", "report"))
    args = parser.parse_args(argv)
    return report() if args.mode == "report" else check()


if __name__ == "__main__":
    raise SystemExit(main())
