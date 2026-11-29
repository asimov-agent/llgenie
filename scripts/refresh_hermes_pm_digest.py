#!/usr/bin/env python3
"""Re-record a PM tool entry's tree digest after an in-place, build-time edit.

Hermes PM verifies an installed tool by comparing the digest of its realized
bytes with the digest recorded when the entry was published (pm/store.py
``tree_digest`` / pm/install.py ``_entry_verified``). The agent image upgrades
pip *inside* the PM-managed python entry to clear GHSA-6v7p-g79w-8964; that
changes the bytes without telling PM. At `hermes plugins enable nerve`,
sync_venv sees a mismatch, republishes python, and the `.previous-` rename
crosses a Docker layer boundary ([Errno 18], issue #3161, run 46211673792 job
141186591667). Recording the digest of the already-realized entry keeps PM's
facts truthful without reinstalling anything and without skipping the plugin.

Uses PM's own digest function and Facts.record API — no hand-rolled hashing and
no edit of PM's lockfile or code. HERMES_PM_ROOT lets a test point this script
at a stub PM tree; in the image it defaults to ${HERMES_HOME}/hermes-agent.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def record(package: str) -> str:
    home = Path(os.environ.get("HERMES_HOME", str(Path.home() / ".hermes")))
    pm_root = Path(os.environ.get("HERMES_PM_ROOT", str(home / "hermes-agent")))
    sys.path.insert(0, str(pm_root))

    from pm.install import _facts, _store  # noqa: PLC0415  (runtime import: PM lives in the image)
    from pm.store import tree_digest  # noqa: PLC0415

    facts, store = _facts(), _store()
    fact = facts.get(package)
    if fact is None or not fact.get("entry"):
        raise SystemExit(f"[pm-digest] no recorded entry for {package!r}; refusing to guess")
    entry = store.entry(fact["entry"])
    if not entry.is_dir():
        raise SystemExit(f"[pm-digest] recorded entry {entry} is missing; refusing to record")

    digest = tree_digest(entry)
    facts.record(
        package,
        fact["version"],
        fact["entry"],
        fact["env"],
        store.root,
        target=fact.get("target"),
        artifacts=fact.get("artifacts"),
        digest=digest,
    )
    return digest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", default="python", help="PM tool whose realized digest changed")
    args = parser.parse_args(argv)
    digest = record(args.package)
    print(f"[pm-digest] {args.package}: recorded realized tree digest {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
