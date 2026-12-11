"""Per-engine pin holds: the newest release an engine may be bumped to (issue #6546).

An engine whose newest upstream release cannot answer the flags its skill documents is held below
that release. The hold is data (`data/engine-pin-holds.json`), read by the bump producer before it
writes a pin, by the bump PR body, and by `tests/test_engine_pins_hold.py`, so the three never
disagree.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

HOLDS_PATH = Path(__file__).resolve().parent.parent / "data" / "engine-pin-holds.json"


def load(path: Path | None = None) -> dict[str, dict]:
    """Every hold, keyed by engine id; each carries `below`, `issue` and `reason`."""
    return json.loads((path or HOLDS_PATH).read_text(encoding="utf-8"))


def version_key(tag: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", tag))


def hold_for(engine: str, path: Path | None = None) -> dict | None:
    return load(path).get(engine)


def allowed(engine: str, tag: str, path: Path | None = None) -> bool:
    """True when `tag` is below the engine's hold (or the engine carries none)."""
    hold = hold_for(engine, path)
    return hold is None or version_key(tag) < version_key(hold["below"])


def describe(engine: str, path: Path | None = None) -> str:
    """One PR-body line stating the hold, or '' for an engine with none."""
    hold = hold_for(engine, path)
    if hold is None:
        return ""
    return (f"- **Pin hold:** `{engine}` is held below `{hold['below']}` (issue #{hold['issue']}): "
            f"{hold['reason']}.")
