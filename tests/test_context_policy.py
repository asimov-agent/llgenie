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
