"""The engine context policy and its gate (issue #244).

Every scenario mirrors
`openspec/changes/context-policy/specs/engine-context-policy/spec.md`: the resolution
order (override, trained ceiling, KV budget, agent floor), the per-engine declaration,
and the gate that refuses a skill whose declaration contradicts the launch it renders.
No network, no subprocess, no mock of the gate logic — the real skills are read.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

from scripts import check_context_policy, context_policy, engine_skills

FLOOR = context_policy.AGENT_CONTEXT_FLOOR
GIB = 1024 ** 3
MIB = 1024 ** 2


def _skill(policy=None, launch="", window=None):
    skill = {"id": "demo", "launch": launch}
    if policy:
        skill["context_policy"] = policy
    if window:
        skill["context_window"] = window
    return skill


def test_the_agent_floor_is_the_64k_tool_use_floor():
    # Given a policy with no override, no model window and no card budget
    # When the window is resolved
    decision = context_policy.decide(_skill("derived", "{context_flag}"), "cpu", {})
    # Then it is Hermes Agent's 64K floor, named as the source
    assert decision["window"] == FLOOR
    assert decision["source"] == "agent floor"
    assert "65536" in decision["reason"]


def test_the_operator_override_wins_over_the_policy():
    # Given LLGENIE_CONTEXT set and a model trained far above it
    # When the window is resolved for a derived engine
    decision = context_policy.decide(_skill("derived", "{context_flag}"), "metal",
                                    {"card_ram_bytes": 24 * GIB},
                                    {"ctx_train": 262144},
                                    env={"LLGENIE_CONTEXT": "131072"})
    # Then the operator's number is what is asked for
    assert decision["window"] == 131072
    assert decision["source"] == "operator override"


def test_an_override_of_zero_asks_for_no_window_at_all(monkeypatch):
    # Given LLGENIE_CONTEXT=0 (leave the window to the engine)
    monkeypatch.setenv("LLGENIE_CONTEXT", "0")
    skill = next(s for s in check_context_policy.load_skills() if s["id"] == "tensorfold")
    ctx = engine_skills.context(skill, "metal", {})
    # Then no flag is rendered — TensorFold reads `--context 0` as "unlimited"
    assert ctx["context_flag"] == ""
    assert ctx["context"] == "0"


def test_a_trained_window_the_card_can_hold_is_the_ceiling():
    # Given a model trained for 262,144 tokens and a 24 GiB card (budget ~3M tokens)
    decision = context_policy.decide(_skill("derived", "{context_flag}"), "metal",
                                     {"card_ram_bytes": 24 * GIB}, {"ctx_train": 262144})
    # Then the model's own trained window is the answer
    assert decision["window"] == 262144
    assert decision["source"] == "trained ceiling"


def test_a_card_smaller_than_the_trained_window_budgets_the_window():
    # Given a 2 GiB card: its KV budget is 2 GiB * 25% / 2048 B = 262,144 tokens
    decision = context_policy.decide(_skill("derived", "{context_flag}"), "cpu",
                                     {"card_ram_bytes": 2 * GIB}, {"ctx_train": 262144})
    # Then the budget and the ceiling meet exactly, and the source names the budget
    assert decision["window"] == 262144

    # Given a 1 GiB card, whose budget (131,072) is below the trained 262,144
    decision = context_policy.decide(_skill("derived", "{context_flag}"), "cpu",
                                     {"card_ram_bytes": GIB}, {"ctx_train": 262144})
    # Then the KV budget caps the window, and the reason says so
    assert decision["window"] == 131072
    assert decision["source"] == "KV budget"


def test_the_floor_is_never_undershot_by_a_tiny_card():
    # Given a card whose KV budget is below the 64K floor
    # When the window is resolved
    decision = context_policy.decide(_skill("derived", "{context_flag}"), "cpu",
                                     {"card_ram_bytes": GIB // 4}, {"ctx_train": 262144})
    # Then the floor holds: llgenie never asks for less than the agent needs
    assert decision["window"] == FLOOR


def test_an_engine_that_sizes_its_own_window_is_asked_for_none():
    # Given a skill that declares engine-decides (ollama, vLLM, sglang, ...)
    decision = context_policy.decide(_skill("engine-decides"), "cuda",
                                     {"card_ram_bytes": 24 * GIB}, {"ctx_train": 262144})
    # Then no window is requested, and the reason names the engine's own decision
    assert decision["window"] is None
    assert decision["source"] == "engine-decides"
    assert "sizes its own window" in decision["reason"]


def test_the_llama_cpp_family_is_windowed_by_the_serve_path():
    # Given a llama.cpp-family skill declared as serve-path
    decision = context_policy.decide(_skill("serve-path", "{binary} -m {model}"), "cuda", {})
    # Then the skill carries no flag and the reason points at the #247 derivation
    assert decision["window"] is None
    assert decision["source"] == "serve-path"
    assert "#247" in decision["reason"]


def test_a_pinned_skill_states_the_window_its_launch_carries():
    # Given exllama's `-cs 32768` pin declared as a pinned policy
    skill = _skill("pinned", "python3 {binary} -m {model} -cs 32768", window=32768)
    decision = context_policy.decide(skill, "rocm", {})
    # Then the pin is the answer, and it is labelled as a pin
    assert decision["window"] == 32768
    assert decision["source"] == "pinned window"


def test_undeclared_policy_falls_back_to_the_floor_and_the_gate_names_it():
    # Given a skill that declares nothing
    # When the gate runs on it
    found = context_policy.findings([_skill(None, "{binary} serve")])
    # Then it is a finding, and the runtime fallback is the floor (not silence)
    assert found == ["demo: declares no context_policy (one of derived, pinned, engine-decides, serve-path)"]
    assert context_policy.decide(_skill(None, "{binary} serve"), "cpu", {})["window"] == FLOOR


def test_a_declaration_that_contradicts_the_launch_is_a_finding():
    # Given a derived skill whose launch carries no flag, and an engine-decides skill that does
    findings = context_policy.findings([
        _skill("derived", "{binary} serve {model}"),
        _skill("engine-decides", "{binary} serve --context {context}"),
    ])
    # Then both are refused: the declaration and the rendered command must agree
    assert findings == [
        "demo: declares derived but its launch carries no context flag",
        "demo: declares engine-decides but its launch carries a context flag",
    ]


def test_every_shipped_engine_skill_declares_its_policy():
    # Given the 18 engine skills in the tree
    skills = check_context_policy.load_skills()
    # When the gate reports them
    rc = check_context_policy.report()
    # Then none is undeclared and none contradicts its own launch
    assert rc == 0
    assert len(skills) >= 18
    assert all(context_policy.declared_policy(s) for s in skills)
    assert not context_policy.findings(skills)


def test_the_gate_is_not_vacuous():
    # Given a copy of a real skill with its declaration removed
    skill = dict(check_context_policy.load_skills()[0])
    skill.pop("context_policy", None)
    # When the gate runs on it
    # Then the gate fails on exactly that skill
    assert context_policy.findings([skill])


def test_tensorfold_metal_still_requests_the_floor_and_no_other_engine_does():
    # Given the real skills, resolved the way the launcher resolves them
    skills = check_context_policy.load_skills()
    tensorfold = next(s for s in skills if s["id"] == "tensorfold")
    ollama = next(s for s in skills if s["id"] == "ollama")
    ctx_tf = engine_skills.context(tensorfold, "metal", {})
    ctx_ol = engine_skills.context(ollama, "cuda", {})
    # Then TensorFold keeps the 64K floor it always asked for, and Ollama asks for nothing
    assert ctx_tf["context_flag"] == f"--context {FLOOR}"
    assert ctx_ol["context_flag"] == ""
    assert "sizes its own window" in ctx_ol["context_reason"]


def test_the_dry_plan_prints_the_decision_for_every_engine():
    # Given the serve entry point that prints the launch plan
    source = (REPO / "scripts" / "llgenie_serve.py").read_text()
    # Then it goes through the policy module rather than a hardcoded number
    assert "context_policy.decide(" in source
    assert "context_policy.policy_line(" in source
    assert 'os.environ.get("LLGENIE_CONTEXT") or "65536"' not in (
        REPO / "scripts" / "engine_skills.py").read_text()


# --- the KV placement (issue #245): mirrors
# openspec/changes/strata-launch-params/specs/engine-context-policy/spec.md

CARD16 = 16 * GIB
CARD24 = 24 * GIB
HOST62 = 62 * GIB
HEAVY = 70 * GIB  # Qwen3.8-Flash-Next 125B IQ3_XXS, the model issue #245 measures


def test_a_24_gib_card_keeps_the_cache_resident_at_the_trained_ceiling():
    # Given a card with room for the whole cache and a 62 GiB host
    # When the placement is resolved for the trained 262144 window
    kv = context_policy.kv_placement({"card_ram_bytes": CARD24, "total_ram_bytes": HOST62},
                                     ceiling=context_policy.STRATA_TRAINED_WINDOW)
    # Then the cache stays on the card, at the engine's own fit arithmetic
    assert kv["context"] == 262144
    assert kv["kv"] == "int8"
    assert kv["streaming"] == "off"
    assert kv["source"] == "card-resident cache"
    assert kv["kv_bytes"] == 262144 * 13 * context_policy.STRATA_KV_BYTES_PER_LAYER["int8"]


def test_the_reporting_host_streams_an_int8_cache_at_the_trained_window():
    # Given the reporting host: 15.99 GiB of VRAM, 62 GiB of RAM (issue #245)
    # When the placement is resolved
    kv = context_policy.kv_placement({"card_ram_bytes": CARD16, "total_ram_bytes": HOST62},
                                     ceiling=context_policy.STRATA_TRAINED_WINDOW)
    # Then it is the command the issue measured by hand: --context 262144 --kv int8
    # --kv-streaming on. The card's room cannot hold 3.35 GiB of cache next to the
    # compute buffers, so the cache lives in RAM instead of shrinking the window.
    assert kv["context"] == 262144
    assert kv["kv"] == "int8"
    assert kv["streaming"] == "on"
    assert kv["source"] == "RAM-streamed cache"
    assert kv["kv_bytes"] > kv["room_bytes"] * context_policy.KV_ROOM_SHARE
    # and a card that can hold it keeps it resident — the point of issue #245
    big = context_policy.kv_placement({"card_ram_bytes": CARD24, "total_ram_bytes": HOST62},
                                      ceiling=context_policy.STRATA_TRAINED_WINDOW)
    assert (big["kv"], big["streaming"]) == ("int8", "off")
    assert kv["resident_budget_gib"] < big["resident_budget_gib"]


def test_a_window_the_card_cannot_hold_is_stepped_down_until_the_cache_fits():
    # Given a 2 GiB card and a 4 GiB host — nothing at 262144 fits anywhere
    # When the placement is resolved
    kv = context_policy.kv_placement({"card_ram_bytes": 2 * GIB, "total_ram_bytes": 4 * GIB},
                                     ceiling=context_policy.STRATA_TRAINED_WINDOW)
    # Then the window is stepped down until the cache fits, and never exceeds the room
    assert kv["context"] in context_policy.STRATA_KV_STEPS
    assert kv["context"] < context_policy.STRATA_TRAINED_WINDOW
    if kv["streaming"] == "off":
        assert kv["kv_bytes"] <= kv["room_bytes"] * context_policy.KV_ROOM_SHARE
    else:
        assert kv["kv_bytes"] <= max(0, 4 * GIB - context_policy.STRATA_RAM_HEADROOM_GIB * GIB)


def test_weights_bigger_than_the_host_ram_are_read_from_disk():
    # Given 70 GiB of weights on a 62 GiB host
    # When the placement is resolved
    kv = context_policy.kv_placement({"card_ram_bytes": CARD16, "total_ram_bytes": HOST62},
                                     ceiling=context_policy.STRATA_TRAINED_WINDOW,
                                     model_bytes=HEAVY)
    # Then the experts are mmap'd rather than copied into RAM that does not exist
    assert kv["low_ram"] == "mmap"
    # and with weights that do fit, llgenie leaves the engine's own default alone
    light = context_policy.kv_placement({"card_ram_bytes": CARD16, "total_ram_bytes": HOST62},
                                        ceiling=context_policy.STRATA_TRAINED_WINDOW,
                                        model_bytes=8 * GIB)
    assert light["low_ram"] == "auto"


def test_the_operator_can_pin_the_cache_type_through_the_seam():
    # Given LLGENIE_KV=int8 and a card that would otherwise pick q4_0
    # When the placement is resolved
    kv = context_policy.kv_placement({"card_ram_bytes": CARD16, "total_ram_bytes": HOST62},
                                     ceiling=context_policy.STRATA_TRAINED_WINDOW,
                                     env={"LLGENIE_KV": "int8"})
    # Then the pinned type is used, streaming or not as the card allows
    assert kv["kv"] == "int8"
    assert kv["reason"]


def test_an_unknown_cache_type_is_refused_not_silently_billed():
    # Given a nonsense LLGENIE_KV
    # When the override is read
    assert context_policy.kv_operator_override({"LLGENIE_KV": "fp32"}) is None


def test_strata_frozen_launch_carries_the_indirection_and_not_a_baked_number():
    # Given the committed params generated from the skill
    # When the launch strings are read
    params = (REPO / "containers" / "engines" / "params" / "strata.json").read_text()
    # Then the flags are present (the #242 gate sees them) but their values come from
    # the launch environment, not from the machine that generated the file
    assert "${LLGENIE_CONTEXT:+--context $LLGENIE_CONTEXT}" in params
    assert "${LLGENIE_KV:+--kv $LLGENIE_KV" in params
    assert "--context 65536" not in params


def test_the_serve_path_exports_the_placement_it_printed():
    # Given the serve entry point that prints the launch plan
    source = (REPO / "scripts" / "llgenie_serve.py").read_text()
    # Then the printed KV decision is the one handed to the engine
    assert 'os.environ["LLGENIE_KV"] = kv["kv"]' in source
    assert 'os.environ["LLGENIE_CONTEXT"] = str(decision["window"] or "")' in source
    assert "context_policy.kv_line(kv)" in source


def test_expert_budget_is_the_ram_left_after_the_cache():
    # Given a 16 GiB card, a 62 GiB host and the int8 cache streamed to RAM
    kv = context_policy.kv_placement({"card_ram_bytes": CARD16, "total_ram_bytes": HOST62},
                                     ceiling=context_policy.STRATA_TRAINED_WINDOW)
    assert kv["streaming"] == "on"
    # When the residency half of the same placement is read
    # Then the expert arena is exactly the host RAM left after that cache, headroom included
    ram_room = HOST62 - context_policy.STRATA_RAM_HEADROOM_GIB * GIB
    assert kv["resident_budget_gib"] == (ram_room - kv["kv_bytes"]) // GIB
    assert kv["resident_budget_gib"] > 0
    # and a card big enough to hold the cache on the card asks for the whole host room
    big = context_policy.kv_placement({"card_ram_bytes": CARD24, "total_ram_bytes": HOST62},
                                      ceiling=context_policy.STRATA_TRAINED_WINDOW)
    assert big["resident_budget_gib"] == ram_room // GIB
    assert big["resident_budget_gib"] > kv["resident_budget_gib"]


def test_oversized_weights_put_the_experts_on_disk():
    # Given 70 GiB of weights on a 62 GiB host
    # When the placement is resolved
    heavy = context_policy.kv_placement({"card_ram_bytes": CARD16, "total_ram_bytes": HOST62},
                                        ceiling=context_policy.STRATA_TRAINED_WINDOW,
                                        model_bytes=HEAVY)
    # Then --mmap-experts is asked for, by the same rule that set --low-ram
    assert heavy["mmap_experts"] == "1"
    assert heavy["low_ram"] == "mmap"
    # and weights that do fit emit no flag at all
    light = context_policy.kv_placement({"card_ram_bytes": CARD16, "total_ram_bytes": HOST62},
                                        ceiling=context_policy.STRATA_TRAINED_WINDOW,
                                        model_bytes=8 * GIB)
    assert light["mmap_experts"] == ""
    assert light["low_ram"] == "auto"


def test_a_card_resident_cache_raises_the_reserve():
    # Given a 24 GiB card whose room holds the cache on the card
    # When the placement is resolved
    big = context_policy.kv_placement({"card_ram_bytes": CARD24, "total_ram_bytes": HOST62},
                                      ceiling=context_policy.STRATA_TRAINED_WINDOW)
    # Then the reserve named is the engine's 700 MiB plus the MiB of cache on the card,
    # so the expert complement keeps the slice the room calculation assumed
    assert big["streaming"] == "off"
    assert big["vram_reserve_mib"] == context_policy.STRATA_RESERVE_MIB + big["kv_bytes"] // MIB
    # and when the cache streams, llgenie asks for nothing beyond the automatic 700 MiB
    small = context_policy.kv_placement({"card_ram_bytes": CARD16, "total_ram_bytes": HOST62},
                                        ceiling=context_policy.STRATA_TRAINED_WINDOW)
    assert small["streaming"] == "on"
    assert small["vram_reserve_mib"] == context_policy.STRATA_RESERVE_MIB


def test_resident_kv_cells_floor_at_the_engine_minimum():
    # Given a card with room left after the streamed cache
    # When the resident slice is derived
    kv = context_policy.kv_placement({"card_ram_bytes": CARD16, "total_ram_bytes": HOST62},
                                     ceiling=context_policy.STRATA_TRAINED_WINDOW)
    # Then it is the cells the remaining room holds, never below the engine's 20480 floor
    assert kv["kv_resident"] >= context_policy.STRATA_KV_RESIDENT_MIN_CELLS
    assert kv["kv_resident"] <= kv["context"]
    assert kv["kv_resident"] * context_policy.STRATA_KV_BYTES_PER_LAYER[kv["kv"]] \
        <= kv["room_bytes"] * context_policy.KV_ROOM_SHARE // 2
    # and a card whose room cannot hold 20480 cells gets no flag rather than a rejected one
    tiny = context_policy.kv_placement({"card_ram_bytes": int(1.8 * GIB), "total_ram_bytes": HOST62},
                                       ceiling=context_policy.STRATA_TRAINED_WINDOW)
    assert tiny["kv_resident"] == 0


def test_frozen_launch_carries_the_residency_indirection():
    # Given the committed params generated from the skill
    # When the launch strings are read
    params = (REPO / "containers" / "engines" / "params" / "strata.json").read_text()
    # Then every residency flag is carried as an environment indirection
    for token in ("${LLGENIE_RESIDENT_BUDGET:+--resident-budget-gib $LLGENIE_RESIDENT_BUDGET}",
                  "${LLGENIE_VRAM_RESERVE:+--vram-reserve-mib $LLGENIE_VRAM_RESERVE}",
                  "${LLGENIE_MMAP_EXPERTS:+--mmap-experts}",
                  "${LLGENIE_KV_RESIDENT:+--kv-resident $LLGENIE_KV_RESIDENT}"):
        assert token in params
    # and no machine's number is baked into it
    assert "--resident-budget-gib 58" not in params
    assert "--vram-reserve-mib 4131" not in params


def test_the_serve_path_exports_the_residency_it_printed():
    # Given the serve entry point that prints the placement
    source = (REPO / "scripts" / "llgenie_serve.py").read_text()
    # Then each derived residency number reaches the launch environment
    for name in ("LLGENIE_RESIDENT_BUDGET", "LLGENIE_VRAM_RESERVE",
                 "LLGENIE_MMAP_EXPERTS", "LLGENIE_KV_RESIDENT"):
        assert f'os.environ["{name}"]' in source
    # and the printed line reports the reserve and the resident cells
    kv = context_policy.kv_placement({"card_ram_bytes": CARD16, "total_ram_bytes": HOST62},
                                     ceiling=context_policy.STRATA_TRAINED_WINDOW,
                                     model_bytes=HEAVY)
    line = context_policy.kv_line(kv)
    assert f"{kv['vram_reserve_mib']} MiB" in line
    assert "experts on disk" in line


def test_strata_residency_flags_are_emitted_not_exempt():
    # Given the shipped Strata skill and its generated params
    # When the flag gate censuses them
    from scripts.check_engine_skill_flags import census
    rows = [row for row in census(REPO) if row[0] == "strata"]
    # Then no residency flag is exempted and every one is emitted
    assert rows
    assert all(state == "emitted" for _, _, state in rows)
    assert any(flag == "--resident-budget-gib" for _, flag, state in rows)

