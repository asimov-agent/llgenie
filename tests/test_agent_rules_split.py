#!/usr/bin/env python3
"""The Loop gate lives in a rule file the root file links (issue #6204).

AGENTS.md is loaded into every session, so a 568-line topic section inside it costs every lane
that never touches the loop. The split leaves a pointer in the root file and the eleven durable
rules in `agents/rules/loop-gate.md`. This test is the shape check: the root file still names the
rule and the link, the rule file exists, carries the heading, the `make loop` command, and all
eleven sub-rules, and nothing in the root file still holds the section body.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "AGENTS.md"
RULE = ROOT / "agents" / "rules" / "loop-gate.md"
#: The eleven sub-rules of the loop gate, each named by a substring of its `###` heading
#: (issue #6204).
SUB_RULES = (
    "NO fallback implementations",
    "Inference servers run ONLY",
    "Engine bump dependencies",
    "NO SKIPPED TESTS",
    "Business logic is never mocked",
    "engines by id, never by index",
    "vendored registry is additive only",
    "monitored, green PR",
    "Given / When / Then",
    "Documentation is part of the change",
    "Local GPU verification",
)


def _root_section(text: str, heading: str) -> str:
    """The body of a `## ` section, up to the next `## ` heading."""
    lines = text.splitlines()
    heads = [i for i, line in enumerate(lines) if line.startswith("## ")]
    start = next((i for i in heads if heading in lines[i]), None)
    if start is None:
        return ""
    following = [i for i in heads if i > start]
    end = following[0] if following else len(lines)
    return "\n".join(lines[start + 1:end])


def test_the_root_file_links_the_rule_file():
    # Given the root instruction file
    text = AGENTS.read_text(encoding="utf-8")

    # When  its Loop-gate section is read
    section = _root_section(text, "## Loop gate")

    # Then  it points at the rule file and keeps the command
    assert "agents/rules/loop-gate.md" in section
    assert "make loop" in section
    # ... and the body of the section is a pointer, not the rulebook
    assert len(section.splitlines()) <= 10
    assert not any(head in section for head in SUB_RULES)


def test_the_rule_file_carries_the_moved_section():
    # Given the rule file the split produced
    text = RULE.read_text(encoding="utf-8")

    # When  it is read
    lines = text.splitlines()

    # Then  it is a titled rule document with the loop command and every sub-rule
    assert lines[0].startswith("# Loop gate")
    assert "make loop" in text
    assert len(text.splitlines()) >= 500
    for head in SUB_RULES:
        assert any(head in line for line in lines if line.startswith("### "))


def test_the_split_moved_more_than_it_left_behind():
    # Given the two documents the split produced
    agents = AGENTS.read_text(encoding="utf-8")
    rule = RULE.read_text(encoding="utf-8")

    # When  their sizes are compared
    moved = len(rule.splitlines())
    root_sections = [len(part.splitlines()) for part in re.split(r"\n## ", agents) if part]

    # Then  no root section is as long as the rule file — the section really moved
    assert max(root_sections) < moved
    assert moved > 500
