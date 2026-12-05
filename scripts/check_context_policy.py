#!/usr/bin/env python3
"""`make check-context-policy` / `make context-policy-report` (issue #244).

The gate for the context policy in `scripts/context_policy.py`: every engine skill
must declare how it participates in the policy, and the declaration must not
contradict the launch the skill renders. A skill that asks for nothing is fine — it
must say so.

Usage:
    python3 scripts/check_context_policy.py check    # exit 0 = OK, 1 = a finding
    python3 scripts/check_context_policy.py report   # the policy + one line per engine
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    from . import engine_skills, context_policy  # type: ignore
except ImportError:  # script mode
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import engine_skills  # type: ignore
    import context_policy  # type: ignore

REPO = Path(__file__).resolve().parents[1]


def load_skills() -> list[dict]:
    """Every engine skill, read through the ONE front-matter loader (issue #795)."""
    skills = []
    for path in sorted((REPO / "skills" / "engines").glob("*/SKILL.md")):
        skill = engine_skills.load_skill(path)
        skill["path"] = str(path)
        skills.append(skill)
    return skills


def report() -> int:
    skills = load_skills()
    print("Context policy (issue #244), in resolution order:")
    print("  1. LLGENIE_CONTEXT override (0 = ask for nothing)")
    print("  2. the model's trained context_length (ceiling)")
    print(f"  3. KV budget: {context_policy.KV_MEMORY_SHARE:.0%} of the card "
          f"at {context_policy.KV_BYTES_PER_TOKEN_DEFAULT} B/token")
    print(f"  4. the agent floor: {context_policy.AGENT_CONTEXT_FLOOR} tokens")
    print()
    for skill in skills:
        name = skill.get("id") or skill.get("name")
        policy = context_policy.declared_policy(skill) or "undeclared"
        flag = "yes" if context_policy.skill_context_flag(skill) else "no"
        print(f"  {name:<28} {policy:<14} context flag={flag}")
    found = context_policy.findings(skills)
    if found:
        print("\nfindings:")
        for finding in found:
            print(f"  - {finding}")
        return 1
    print(f"\n[context-policy] OK: {len(skills)} engine skill(s), every one declares a policy")
    return 0


def check() -> int:
    skills = load_skills()
    found = context_policy.findings(skills)
    if found:
        print("findings:")
        for finding in found:
            print(f"  - {finding}")
        print(f"[context-policy] FAILED: {len(found)} finding(s) across {len(skills)} engine skill(s)")
        return 1
    print(f"[context-policy] OK: {len(skills)} engine skill(s), every one declares a policy "
          f"that matches the launch it renders")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check or print the engine context policy")
    ap.add_argument("command", choices=("check", "report"), nargs="?", default="check")
    args = ap.parse_args(argv)
    return check() if args.command == "check" else report()


if __name__ == "__main__":
    sys.exit(main())
