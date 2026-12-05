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

from env_seam import env_seam  # operator seams: LLGENIE_KV wins over the LLAMA_KV alias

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

    ceiling = trained_ceiling(meta) or model_map_ceiling(skill.get("id", ""))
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


# ---------------------------------------------------------------------------
# KV placement: which KV type the cache uses and where it lives (issue #245)
# ---------------------------------------------------------------------------
#: Bytes per token per attention layer for every KV type the engine accepts, read from
#: `UD_FIT_KV_BYTES` in the pinned vendored `setup.py` (ref 0a80d5e5ed2f, whose comment
#: fixes the served files at 13 attention layers). llgenie does not invent these numbers:
#: they are the engine's own fit table.
STRATA_KV_BYTES_PER_LAYER = {"fp16": 2112, "int8": 1056, "q4_0": 576, "k8v4": 816}
STRATA_KV_LAYERS = 13
#: The types llgenie asks for, in the engine's own order of harm: the cache in 4 bits
#: before a shorter window (`unsloth_small_card_plan`).
STRATA_KV_ORDER = ("int8", "q4_0")
#: The window ladder llgenie steps down when neither KV type fits: the trained ceiling
#: first, then the engine's own steps.
STRATA_KV_STEPS = (65536, 32768, 16384, 8192)
#: What the card must already hold before a KV byte fits: the CUDA/HIP runtime context
#: (`UD_FIT_RUNTIME_MIB`), the MTP draft layer (`UD_FIT_MTP_MIB`) and the engine's own
#: VRAM reserve (`VISION["gpu"]["reserve_mib"]`).
STRATA_RUNTIME_MIB = 250
STRATA_DRAFT_MIB = 802
STRATA_RESERVE_MIB = 700
#: The share of the room the cache may take on the card. Distinct from KV_MEMORY_SHARE
#: (which budgets a *window* against a generic 2 KB/token cache): here the cache is
#: measured against the engine's own fit table, and the rest of the room is left for the
#: expert cache Strata streams — the whole point of the engine. A cache bigger than this
#: fifth of the room is pushed to RAM with `--kv-streaming on` instead of squeezing the
#: experts out. That is the boundary that makes a 24 GiB card and a 16 GiB card place the
#: same model's cache differently (issue #245).
KV_ROOM_SHARE = 0.2
#: RAM the OS, the Python server and the streaming buffers keep out of the expert budget
#: when llgenie names a `--resident-budget-gib`.
STRATA_RAM_HEADROOM_GIB = 4
#: The engine's own floor for `--kv-resident`: "keep N cells of each QSA layer in VRAM
#: (min 20480)", read from `usage()` in the pinned `engine/src/program/generate.cpp`
#: (issue #5931). A smaller number is not a smaller cache, it is a rejected flag.
STRATA_KV_RESIDENT_MIN_CELLS = 20480
#: The window assumed when no GGUF metadata is in hand at plan time: every family in the
#: vendored map is trained to 262,144 at the pin (issue #243).
STRATA_TRAINED_WINDOW = 262144
MIB = 1024 ** 2
GIB = 1024 ** 3

KV_POLICIES = ("derived", "engine-decides")
#: The KV type, its placement and the expert budget are resolved AT LAUNCH from the
#: environment llgenie exports (scripts/llgenie_serve.py), never baked into the frozen
#: params: the same image runs on a 24 GiB and a 16 GiB card, so a baked number would be
#: someone else's hardware (issue #245). The `:+` form is what makes the gate see the
#: flag as emitted while leaving the engine's own default when nothing is exported.
KV_FLAG_TOKENS = ("--kv ", "--kv-streaming ")


def declared_kv_policy(skill: dict) -> str | None:
    policy = skill.get("kv_policy")
    if isinstance(policy, dict):
        policy = policy.get("common") or next(iter(policy.values()), None)
    return policy if policy in KV_POLICIES else None


def kv_bytes_per_token(kv: str, layers: int = STRATA_KV_LAYERS) -> int:
    """Bytes one token of cache costs at `kv`, straight from the engine's fit table."""
    try:
        return int(STRATA_KV_BYTES_PER_LAYER[kv]) * int(layers)
    except KeyError:
        raise KeyError(f"Strata has no {kv!r} KV type (one of "
                       f"{', '.join(sorted(STRATA_KV_BYTES_PER_LAYER))})") from None


def model_map_ceiling(skill_id: str) -> int | None:
    """The trained window the vendored model map carries, or None when the engine has no
    map (issues #243, #245). Never a hardcoded per-engine guess."""
    try:
        data = json.loads((REPO_ROOT / "data" / f"{skill_id}_models.json").read_text())
    except (OSError, ValueError):
        return None
    windows = [int(f.get("context") or 0) for f in (data.get("families") or {}).values()]
    return max([w for w in windows if w > 0] or [])


def kv_room_bytes(hw: dict) -> int:
    """The memory the launch's card has for the cache before the runtime, the draft
    layer and the engine's reserve are paid for (issue #245)."""
    card = int(hw.get("card_ram_bytes") or hw.get("total_ram_bytes") or 0)
    if card <= 0:
        return 0
    overhead = (STRATA_RUNTIME_MIB + STRATA_DRAFT_MIB + STRATA_RESERVE_MIB) * MIB
    return max(0, card - overhead)


def kv_operator_override(env: dict | None = None) -> str | None:
    """`LLGENIE_KV` verbatim, or None when unset/blank/unknown (issue #245)."""
    raw = str(env_seam("LLGENIE_KV", "LLAMA_KV", env) or "").strip().lower()
    return raw if raw in STRATA_KV_BYTES_PER_LAYER else None


def kv_placement(hw: dict, ceiling: int | None = None, model_bytes: int | None = None,
                 env: dict | None = None) -> dict[str, Any]:
    """Resolve the KV type, its placement and the expert budget for one launch.

    Order: the operator's `LLGENIE_KV`, then — for each KV type in the engine's own order
    of harm — the trained window resident on the card if the card's room allows, the same
    window streamed to RAM if the host's RAM allows, and only then the window stepped down.
    Each answer names why. Resident beats streamed for the same type; a bigger cache beats a
    shorter window, which is the order the engine's own `unsloth_small_card_plan` uses.
    `model_bytes` (the weights on disk) decides `--low-ram`: when the weights do not fit
    the RAM left on the host, the experts are read from disk (`mmap`) instead of copied.
    """
    ceiling = int(ceiling or STRATA_TRAINED_WINDOW)
    room = kv_room_bytes(hw)
    share = int(room * KV_ROOM_SHARE)
    ram = int(hw.get("total_ram_bytes") or 0)
    ram_room = max(0, ram - STRATA_RAM_HEADROOM_GIB * GIB)

    override = kv_operator_override(env)
    types = (override,) if override else STRATA_KV_ORDER

    def placement(window: int, kv: str, streaming: str, source: str) -> dict[str, Any]:
        resident = int(window * kv_bytes_per_token(kv))
        budget = max(0, (ram_room - resident) // GIB) if streaming == "on" else max(0, ram_room // GIB)
        # `auto` is the engine's own default; llgenie only overrides it when it has a
        # measured reason: weights bigger than the RAM left on this host cannot be
        # copied into it, so the experts are read from disk.
        if model_bytes and model_bytes > ram_room:
            low_ram = "mmap"
        else:
            low_ram = "auto"
        # The engine's automatic reserve is 700 MiB and the pinned source comments it as
        # "no smaller automatic reserve" (#496). When llgenie puts the cache on the card it
        # names the reserve that keeps the expert complement whole — the number this room
        # calculation already assumed — instead of leaving it to a default (issue #5931).
        reserve_mib = STRATA_RESERVE_MIB + (resident // MIB if streaming == "off" else 0)
        # `--kv-resident N` keeps N cells of each layer in VRAM while the rest streams, so it
        # is only asked for a cache that streams. Half the card room is the ceiling llgenie
        # gives the resident slice, and the engine rejects anything under 20480 cells: when
        # the room cannot hold that many, no flag is emitted at all.
        kv_resident = 0
        if streaming == "on":
            cells = (share // 2) // STRATA_KV_BYTES_PER_LAYER[kv]
            if cells >= STRATA_KV_RESIDENT_MIN_CELLS:
                kv_resident = min(window, cells)
        return {"context": window, "kv": kv, "streaming": streaming,
                "resident_budget_gib": budget,
                "low_ram": low_ram,
                "vram_reserve_mib": reserve_mib,
                "mmap_experts": "1" if low_ram == "mmap" else "",
                "kv_resident": kv_resident,
                "kv_bytes": resident, "room_bytes": room, "source": source,
                "reason": f"{resident / GIB:.2f} GiB of cache at {kv} against "
                         f"{share / GIB:.2f} GiB of card room ({room / GIB:.2f} GiB after "
                         f"{STRATA_RUNTIME_MIB} MiB runtime, {STRATA_DRAFT_MIB} MiB draft and "
                         f"{STRATA_RESERVE_MIB} MiB reserve)"}

    windows = (ceiling,) + tuple(w for w in STRATA_KV_STEPS if w < ceiling)
    for window in windows:
        for kv in types:
            need = window * kv_bytes_per_token(kv)
            if need <= share:
                return placement(window, kv, "off",
                                 "card-resident cache" if window == ceiling else "stepped-down window")
            if need <= ram_room:
                return placement(window, kv, "on",
                                 "RAM-streamed cache" if window == ceiling else "stepped-down window, streamed")

    smallest = min(STRATA_KV_STEPS)
    return placement(smallest, types[-1], "on", "smallest ladder window")


def kv_line(decision: dict[str, Any]) -> str:
    """One readable line for --dry: what the cache will be and where it lives."""
    if not decision:
        return "KV: not derived (the engine sizes its own cache)"
    where = "on the card" if decision["streaming"] == "off" else "streamed to RAM"
    extra = ""
    if decision.get("kv_resident"):
        extra += f"; {decision['kv_resident']} KV cells kept resident"
    if decision.get("mmap_experts"):
        extra += "; experts on disk"
    return (f"KV cache: {decision['kv']} {where} "
            f"({decision['kv_bytes'] / GIB:.2f} GiB; expert budget "
            f"{decision['resident_budget_gib']} GiB; reserve "
            f"{decision['vram_reserve_mib']} MiB{extra}) — {decision['reason']}")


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
        kv_policy = declared_kv_policy(skill)
        if kv_policy is None:
            continue
        kv_emits = any(tok in skill_launch_text(skill) for tok in KV_FLAG_TOKENS)
        if kv_policy == "derived" and not kv_emits:
            out.append(f"{name}: declares kv_policy derived but its launch carries no KV flag")
        if kv_policy == "engine-decides" and kv_emits:
            out.append(f"{name}: declares kv_policy engine-decides but its launch carries a KV flag")
    return out



if __name__ == "__main__":
    print("the policy CLI lives in scripts/check_context_policy.py "
          "(make check-context-policy / make context-policy-report)")
    sys.exit(0)
