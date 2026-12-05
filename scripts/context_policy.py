#!/usr/bin/env python3
"""The context policy: what window an engine launch asks for, and why (issue #244).

Before this module the repo had one number and no rule: `{context}` in
`scripts/engine_skills.py` was `65536` unless `LLGENIE_CONTEXT` said otherwise,
and only TensorFold's Metal launch used it. Meanwhile the llama.cpp serve path
sizes the window from the model's trained ceiling and the card's KV budget
(issue #247), and other engines inherited the 64K default without ever saying so.
Three "right answers" — the agent floor, the model's trained window, the hardware
budget — with nothing naming which one wins per engine.

This module is the single home of the rule, in resolution order:

    1. operator override   LLGENIE_CONTEXT (0 means "ask for nothing")
    2. trained ceiling     the model's own context_length, when the caller has it
    3. KV/RAM budget       what the card can hold for the cache at the floor type
    4. agent floor         65,536 tokens — Hermes Agent's 64K tool-use floor

An engine declares how it participates in its front matter:

    context_policy: derived         # llgenie derives the window (must carry {context_flag})
    context_policy: pinned          # the skill carries a fixed window at its pin (must carry one)
    context_policy: engine-decides  # the engine sizes it itself (must carry no context flag)
    context_policy: serve-path      # the llama.cpp serve path derives it (#247); the
                                    # skill's own launch carries none

Commands (stdlib only):

    context_policy.py report     # the policy text + one line per engine skill
    context_policy.py check      # exit 1 on any finding (wired to `make check-context-policy`)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "skills" / "engines"

#: Hermes Agent's 64K tool-use floor: the smallest window llgenie ever asks for.
AGENT_CONTEXT_FLOOR = 65536
#: How much of the card's memory the KV cache may take when a window is budgeted.
KV_MEMORY_SHARE = 0.25
#: Conservative KV bytes/token used when the model's shape is not known at plan time.
#: A GGUF KV row is 2 * n_kv_heads * head_dim * dtype_bytes; 2048 B/token is the
#: llama.cpp fp16 order of magnitude for a mid-size MoE, so budgeting on it never
#: over-asks (the serve path replaces it with the real number from the file).
KV_BYTES_PER_TOKEN_DEFAULT = 2048

POLICIES = ("derived", "pinned", "engine-decides", "serve-path")
#: The context flag a skill must (or must not) carry for each declared policy.
CONTEXT_FLAG_REQUIRES = {"derived": True, "pinned": True, "engine-decides": False, "serve-path": False}
#: How each engine names its window: llama.cpp --context, exllama -cs, TensorFold {context_flag}.
CONTEXT_FLAG_TOKENS = ("{context_flag}", "{context}", "--context", "-cs")


def operator_override(env: dict | None = None) -> int | None:
    """`LLGENIE_CONTEXT` verbatim as an int, or None when unset/blank/unparseable.

    A literal `0` is a decision, not an absence: it means "ask for no window" (issue #244).
    """
    raw = str((env or os.environ).get("LLGENIE_CONTEXT") or "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def trained_ceiling(meta: dict | None) -> int | None:
    """The model's own trained window, from the GGUF metadata the serve path reads."""
    if not meta:
        return None
    for key in ("ctx_train", "context_length", "trained_context"):
        value = meta.get(key)
        try:
            window = int(value or 0)
        except (TypeError, ValueError):
            continue
        if window > 0:
            return window
    return None


def budget_tokens(hw: dict, kv_bytes_per_token: int = KV_BYTES_PER_TOKEN_DEFAULT) -> int:
    """Tokens of window the card can hold for the KV cache at the floor share."""
    card_bytes = int(hw.get("card_ram_bytes") or hw.get("total_ram_bytes") or 0)
    if card_bytes <= 0 or kv_bytes_per_token <= 0:
        return 0
    return int(card_bytes * KV_MEMORY_SHARE // kv_bytes_per_token)


def decide(skill: dict, backend: str, hw: dict, meta: dict | None = None,
           env: dict | None = None) -> dict[str, Any]:
    """Resolve the window an engine asks for: (window, source, reason).

    `window` is None when the engine asks for nothing, which is a decision, not a gap.
    """
    override = operator_override(env)
    if override is not None:
        if override <= 0:
            return {"window": None, "source": "operator override",
                    "reason": "LLGENIE_CONTEXT=0: llgenie asks for no window and leaves it "
                             "to the engine"}
        return {"window": override, "source": "operator override",
                "reason": f"LLGENIE_CONTEXT={override} wins over the policy"}

    policy = declared_policy(skill)
    if policy is None:
        return {"window": AGENT_CONTEXT_FLOOR, "source": "agent floor",
                "reason": f"{skill.get('id', 'engine')} declares no context_policy; "
                         f"the {AGENT_CONTEXT_FLOOR} agent floor applies"}

    if policy == "engine-decides":
        return {"window": None, "source": "engine-decides",
                "reason": f"{skill.get('id', 'engine')} sizes its own window; llgenie asks for none"}
    if policy == "serve-path":
        return {"window": None, "source": "serve-path",
                "reason": f"{skill.get('id', 'engine')} is windowed by the llama.cpp serve "
                         f"path: min(trained context, KV budget) (issue #247)"}

    ceiling = trained_ceiling(meta)
    budget = budget_tokens(hw)
    if policy == "pinned":
        pinned = int(skill.get("context_window") or 0)
        if pinned:
            return {"window": pinned, "source": "pinned window",
                    "reason": f"the skill pins {pinned} tokens for the release it builds"}
        return {"window": AGENT_CONTEXT_FLOOR, "source": "agent floor",
                "reason": f"{skill.get('id', 'engine')} pins a window but names no value; "
                         f"the {AGENT_CONTEXT_FLOOR} agent floor is used"}
    if ceiling and budget:
        window = max(AGENT_CONTEXT_FLOOR, min(ceiling, budget))
        which = "trained ceiling" if ceiling <= budget else "KV budget"
        return {"window": window, "source": which,
                "reason": f"min(trained {ceiling}, KV budget {budget}) at the agent floor"}
    if ceiling:
        return {"window": max(AGENT_CONTEXT_FLOOR, ceiling), "source": "trained ceiling",
                "reason": f"the model is trained for {ceiling} tokens; no card budget was "
                         "detected, so the ceiling is requested as-is"}
    return {"window": AGENT_CONTEXT_FLOOR, "source": "agent floor",
            "reason": f"no model window and no card budget: the {AGENT_CONTEXT_FLOOR} "
                     "agent floor is requested"}


def policy_line(decision: dict[str, Any]) -> str:
    """One readable line for `--dry` and the report: what will be asked, and why."""
    window = decision.get("window")
    if window is None:
        return f"Context: not requested ({decision['source']}) — {decision['reason']}"
    return f"Context: {window} tokens ({decision['source']}) — {decision['reason']}"


def declared_policy(skill: dict) -> str | None:
    policy = skill.get("context_policy")
    if isinstance(policy, dict):
        policy = policy.get("common") or next(iter(policy.values()), None)
    return policy if policy in POLICIES else None


def skill_launch_text(skill: dict) -> str:
    """Every launch/pre_launch string of a skill, concatenated, for flag presence."""
    parts = []
    for key in ("launch", "pre_launch", "post_launch", "run_args"):
        value = skill.get(key)
        if isinstance(value, dict):
            parts.extend(str(v) for v in value.values())
        elif value:
            parts.append(str(value))
    return " ".join(parts)


def skill_context_flag(skill: dict) -> bool:
    """Does this skill's launch actually name a window?"""
    launch = skill_launch_text(skill)
    return any(token in launch for token in CONTEXT_FLAG_TOKENS)


def findings(skills: list[dict]) -> list[str]:
    """The gate's verdict per skill: a policy must be declared and must not contradict
    the launch the skill renders."""
    out = []
    for skill in skills:
        name = skill.get("id") or skill.get("name") or str(skill.get("path", "?"))
        policy = declared_policy(skill)
        if policy is None:
            out.append(f"{name}: declares no context_policy (one of {', '.join(POLICIES)})")
            continue
        emits = skill_context_flag(skill)
        if CONTEXT_FLAG_REQUIRES[policy] and not emits:
            out.append(f"{name}: declares {policy} but its launch carries no context flag")
        if not CONTEXT_FLAG_REQUIRES[policy] and emits:
            out.append(f"{name}: declares {policy} but its launch carries a context flag")
    return out



if __name__ == "__main__":
    print("the policy CLI lives in scripts/check_context_policy.py "
          "(make check-context-policy / make context-policy-report)")
    sys.exit(0)
