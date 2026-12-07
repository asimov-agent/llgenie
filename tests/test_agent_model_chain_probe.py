"""Tests for scripts/agent_model_chain_probe.py (issue #6238).

Everything here is hermetic: the catalog payload and the probe results are injected from fixtures, so the
verdict logic is proven without a network call. The publish lane keeps the live probe (`make
check-agent-model-chain`), which is what makes a dead chain fail there (issue #1688: real API tests in CI,
fixtures in the unit battery).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.agent_model_chain_probe import (HERMES_TAGS, load_chain, main, member_status,
                                            primary_member, probe_payload, render, verdict)

CHAIN = """
model:
  default: live/primary:free
  provider: custom
  base_url: https://inference-api.nousresearch.com/v1
  key_env: NOUS_API_KEY
  max_tokens: 16000
  context_window: 1048576
  catalog_known_absent:
    dead/primary:free: 3087
  aliases:
    nous-primary:
      model: live/primary:free
      provider: custom
      base_url: https://inference-api.nousresearch.com/v1
      key_env: NOUS_API_KEY
      max_tokens: 16000
      context_window: 1048576
fallback_providers:
  - model: dead/primary:free
    provider: custom
    base_url: https://inference-api.nousresearch.com/v1
    key_env: NOUS_API_KEY
    context_window: 1048576
  - model: live/paid
    provider: custom
    base_url: https://inference-api.nousresearch.com/v1
    key_env: NOUS_API_KEY
    context_window: 1048576
"""

CATALOG = {"data": [{"id": "live/primary:free", "context_length": 1048576},
                    {"id": "live/paid", "context_length": 1048576}]}
#: what `catalog_from` returns: the id -> published context_length map the verdict reads
CATALOG_IDS = {m["id"]: m["context_length"] for m in CATALOG["data"]}


#: the same chain with every id live, so a test can prove the verdict is empty when nothing is dead
LIVE_CHAIN = CHAIN.replace("dead/primary:free", "live/primary:free").replace(
    "catalog_known_absent:\n    dead/primary:free: 3087\n", "")


#: Measured replies, in the shape probe_member produces: the Hermes-shaped request first, the
#: identity-tagged control only when the first one failed (issue #6240).
ANSWER = {"hermes_status": 200, "hermes_answered": True, "hermes_code": "", "hermes_message": ""}
NOT_FOUND = {"hermes_status": 404, "hermes_answered": False, "hermes_code": "", "hermes_message": "Not found"}
NO_CREDITS = {"hermes_status": 404, "hermes_answered": False, "hermes_code": "insufficient_credits_for_paid_model",
              "hermes_message": "Your account balance is too low to use paid models"}
#: The live chain's actual failure: 400 "missing user tag" as Hermes asks, 200 once the tag is added.
SHAPE_REJECT = {"hermes_status": 400, "hermes_answered": False, "hermes_code": "",
                "hermes_message": "This request is not valid. Check the request parameters. "
                                  "Additional info: missing user tag",
                "tagged_status": 200, "tagged_answered": True, "tagged_code": "", "tagged_message": ""}


def _config(tmp_path: Path, chain: str = CHAIN) -> Path:
    config = tmp_path / "hermes-base-config.yaml"
    config.write_text(chain, encoding="utf-8")
    return config


def _members(config: Path) -> list[dict]:
    return load_chain(config)[0]


def test_the_chain_is_read_in_declaration_order_with_every_source(tmp_path: Path) -> None:
    members = _members(_config(tmp_path))
    assert [m["model"] for m in members] == ["live/primary:free", "dead/primary:free", "live/paid"]
    assert members[0]["sources"] == ["model.default", "alias nous-primary"]
    assert members[1]["sources"] == ["fallback_providers[0]"]
    assert members[1]["tracked"] == 3087


def test_a_member_the_catalog_does_not_list_is_a_finding(tmp_path: Path) -> None:
    config = _config(tmp_path)
    probes = {"live/primary:free": ANSWER, "dead/primary:free": NOT_FOUND, "live/paid": ANSWER}
    findings, live = verdict(_members(config), CATALOG_IDS, probes)
    assert len(findings) == 1
    assert live == ["live/primary:free", "live/paid"]
    assert findings[0].startswith("dead/primary:free (fallback_providers[0]): dead hop")
    assert "#3087" in findings[0]  # a grandfathered absence is still a dead hop


def test_a_listed_member_the_endpoint_refuses_is_a_finding_named_by_its_code(tmp_path: Path) -> None:
    config = _config(tmp_path, chain=LIVE_CHAIN)
    probes = {"live/primary:free": ANSWER, "live/paid": NO_CREDITS}
    findings, live = verdict(_members(config), CATALOG_IDS, probes)
    assert len(findings) == 1
    assert live == ["live/primary:free"]  # the refused hop is out, the answering hop is not
    assert findings[0].startswith("live/paid (fallback_providers[1]): listed in the catalog but refused")
    assert "insufficient_credits_for_paid_model" in findings[0]


def test_a_budget_that_disagrees_with_the_catalog_is_a_finding(tmp_path: Path) -> None:
    config = _config(tmp_path, chain=LIVE_CHAIN)
    shifted = {"live/primary:free": 524288, "live/paid": 1048576}
    probes = {"live/primary:free": ANSWER, "live/paid": ANSWER}
    findings, live = verdict(_members(config), shifted, probes)
    assert len(findings) == 1 and len(live) == 2
    assert "declares context_window 1048576" in findings[0]
    assert "the catalog publishes 524288" in findings[0]


def test_a_hop_that_answers_though_the_catalog_omits_it_is_reported_as_drift(tmp_path: Path) -> None:
    config = _config(tmp_path, chain=LIVE_CHAIN)
    catalog = {"live/primary:free": 1048576}  # live/paid answers but is not listed
    probes = {"live/primary:free": ANSWER, "live/paid": ANSWER}
    findings, live = verdict(_members(config), catalog, probes)
    assert len(findings) == 1
    assert live == ["live/primary:free", "live/paid"]  # it answers, so the chain can run on it
    assert "answers, but the catalog does not list it" in findings[0]
    assert "dead hop" not in findings[0]


def test_a_live_chain_produces_no_finding(tmp_path: Path) -> None:
    config = _config(tmp_path, chain=CHAIN.replace("dead/primary:free", "live/primary:free"))
    probes = {"live/primary:free": ANSWER, "live/paid": ANSWER}
    findings, live = verdict(_members(config), CATALOG_IDS, probes)
    assert findings == [] and sorted(live) == ["live/paid", "live/primary:free"]


def test_a_transport_hiccup_is_reported_but_never_called_a_dead_chain(tmp_path: Path, capsys) -> None:
    config = _config(tmp_path, chain=LIVE_CHAIN)
    hiccup = {"hermes_status": 500, "hermes_answered": False, "hermes_code": "",
              "hermes_message": "Something unexpected happened"}
    probes = {"live/primary:free": hiccup, "live/paid": ANSWER}
    findings, live = verdict(_members(config), CATALOG_IDS, probes)
    assert findings == [] and len(live) == 2
    assert "inconclusive - not a finding" in capsys.readouterr().out


def test_catalog_from_reads_the_payload_the_endpoint_returns() -> None:
    from agent_model_chain_probe import catalog_from

    assert catalog_from(CATALOG) == {"live/primary:free": 1048576, "live/paid": 1048576}


def test_catalog_from_refuses_a_payload_with_no_data(tmp_path: Path) -> None:
    from agent_model_chain_probe import catalog_from

    with pytest.raises(SystemExit):
        catalog_from({"data": []})


def test_the_first_request_is_the_one_hermes_sends_and_carries_no_user_tag() -> None:
    """The gate must measure the request the smoke would actually send, not a repaired one."""
    payload = probe_payload("live/primary:free", HERMES_TAGS)
    assert payload["model"] == "live/primary:free"
    assert payload["messages"] == [{"role": "user", "content": "reply with the word OK"}]
    assert payload["tags"] == ["product=hermes-agent", "client=hermes-client-v0.23.2"]
    assert not any(tag.startswith("user=") for tag in payload["tags"])


def test_a_hop_that_answers_only_with_a_user_tag_is_a_shape_finding_not_a_live_hop(tmp_path: Path) -> None:
    """The id is alive, the client's tag set is not: that is issue #6240, and the chain cannot run on it."""
    config = _config(tmp_path, chain=LIVE_CHAIN)
    probes = {"live/primary:free": ANSWER, "live/paid": SHAPE_REJECT}
    findings, live = verdict(_members(config), CATALOG_IDS, probes)
    assert live == ["live/primary:free"]
    assert len(findings) == 1
    assert "answers only once a `user=` tag is added" in findings[0]
    assert "missing user tag" in findings[0]
    assert "#6240" in findings[0]


def test_a_chain_where_every_hop_needs_the_tag_hermes_omits_has_no_live_hop(tmp_path: Path) -> None:
    """Exactly the state that makes hermes-smoke exit 2: every hop 400s on the shape."""
    config = _config(tmp_path, chain=LIVE_CHAIN)
    probes = {"live/primary:free": SHAPE_REJECT, "live/paid": SHAPE_REJECT}
    _, live = verdict(_members(config), CATALOG_IDS, probes)
    assert live == []


def test_the_report_names_every_member_and_ends_with_the_verdict(tmp_path: Path, capsys) -> None:
    config = _config(tmp_path)
    members = _members(config)
    probes = {"live/primary:free": ANSWER, "dead/primary:free": NOT_FOUND, "live/paid": ANSWER}
    findings, live = verdict(members, CATALOG_IDS, probes)
    render(members, CATALOG_IDS, probes, findings, live)
    out = capsys.readouterr().out
    assert "3 chain member(s)" in out
    assert "the catalog lists 2 model(s)" in out
    assert "1 finding(s), but the primary hop answers as Hermes asks" in out
    assert "the fleet boots on live/primary:free" in out
    for model in ("live/primary:free", "dead/primary:free", "live/paid"):
        assert model in out


def test_the_verdict_line_names_a_dead_chain_as_the_chain_not_the_image(tmp_path: Path, capsys) -> None:
    config = _config(tmp_path, chain=LIVE_CHAIN)
    members = _members(config)
    probes = {"live/primary:free": SHAPE_REJECT, "live/paid": NO_CREDITS}
    findings, live = verdict(members, CATALOG_IDS, probes)
    render(members, CATALOG_IDS, probes, findings, live)
    out = capsys.readouterr().out
    assert "400 as Hermes asks" in out
    assert out.rstrip().endswith("no hop that answers the request Hermes sends: the chain is dead, "
                                 "not the image")


def test_a_chain_with_no_ids_refuses_to_pass_vacuously(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as exc:
        load_chain(_config(tmp_path, chain="model:\n  provider: custom\n"))
    assert "refusing to pass vacuously" in str(exc.value)

def test_a_hop_the_endpoint_refuses_still_leaves_the_chain_green_when_another_answers(tmp_path: Path) -> None:
    """The gate reddens only when NOTHING can answer: one live hop is enough for the smoke to work."""
    config = _config(tmp_path, chain=LIVE_CHAIN)
    probes = {"live/primary:free": ANSWER, "live/paid": NO_CREDITS}
    _, live = verdict(_members(config), CATALOG_IDS, probes)
    assert live == ["live/primary:free"]


def test_a_chain_where_no_hop_is_listed_or_answered_has_no_live_hop(tmp_path: Path) -> None:
    config = _config(tmp_path)
    probes = {m["model"]: NOT_FOUND for m in _members(config)}
    _, live = verdict(_members(config), {}, probes)
    assert live == []


def test_member_status_calls_an_unmeasured_listed_hop_live_not_dead(tmp_path: Path) -> None:
    """With no key/identity the probe cannot POST: membership still decides, and no key is never a dead hop."""
    member = _members(_config(tmp_path, chain=LIVE_CHAIN))[0]
    state = member_status(member, CATALOG_IDS, None)
    assert state["live"] and not state["answered"] and state["inconclusive"]

def test_a_listed_hop_that_could_not_be_probed_is_not_called_refused(tmp_path: Path) -> None:
    """No key/identity means no reply, not a refusal: membership decides, and nothing is called dead."""
    config = _config(tmp_path, chain=LIVE_CHAIN)
    members = _members(config)
    findings, live = verdict(members, CATALOG_IDS, {})
    assert findings == []
    assert live == [m["model"] for m in members]


#: issue #6380: the fleet boots on `model.default`. This chain's primary is gone and only the
#: fallback still answers - the exact state that let run 47750766316 pass the gate and then die
#: three steps later in `make hermes-smoke`.
PRIMARY_DEAD_CHAIN = """
model:
  default: dead/primary:free
  provider: custom
  base_url: https://inference-api.nousresearch.com/v1
  key_env: NOUS_API_KEY
  context_window: 1048576
fallback_providers:
  - model: live/paid
    provider: custom
    base_url: https://inference-api.nousresearch.com/v1
    key_env: NOUS_API_KEY
    context_window: 1048576
"""

PRIMARY_DEAD_CATALOG = {"data": [{"id": "live/paid", "context_length": 1048576}]}


def _run_probe(tmp_path: Path, chain: str, catalog: dict, probes: dict, extra: tuple[str, ...] = ()) -> int:
    """Run the real entrypoint with the network replaced by fixtures (issue #1688: hermetic in the
    unit battery, live in the lane)."""
    config = _config(tmp_path, chain)
    catalog_path = tmp_path / "catalog.json"
    catalog_path.write_text(json.dumps(catalog), encoding="utf-8")
    probes_path = tmp_path / "probes.json"
    probes_path.write_text(json.dumps(probes), encoding="utf-8")
    return main(["--config", str(config), "--catalog", str(catalog_path),
                "--probe-results", str(probes_path), *extra])


def test_primary_member_is_the_model_default_declaration(tmp_path: Path) -> None:
    members = _members(_config(tmp_path))
    assert primary_member(members)["model"] == "live/primary:free"
    assert "model.default" in primary_member(members)["sources"]


def test_primary_member_falls_back_to_the_first_declaration(tmp_path: Path) -> None:
    chain = "model:\n  provider: custom\n  context_window: 1048576\n" + \
            "fallback_providers:\n  - model: a/first\n  - model: b/second\n"
    members = _members(_config(tmp_path, chain=chain))
    assert primary_member(members)["model"] == "a/first"


def test_the_gate_refuses_a_chain_whose_primary_hop_is_dead(tmp_path: Path, capsys) -> None:
    probes = {"dead/primary:free": NOT_FOUND, "live/paid": ANSWER}
    rc = _run_probe(tmp_path, PRIMARY_DEAD_CHAIN, PRIMARY_DEAD_CATALOG, probes)
    assert rc == 1
    out = capsys.readouterr().out
    assert "the PRIMARY hop dead/primary:free does not" in out
    assert "the fleet boots on it" in out
    assert "#6380" in out


def test_a_dead_fallback_beside_a_live_primary_is_not_fatal(tmp_path: Path) -> None:
    probes = {"live/primary:free": ANSWER, "dead/primary:free": NOT_FOUND, "live/paid": ANSWER}
    assert _run_probe(tmp_path, CHAIN, CATALOG, probes) == 0


def test_a_dead_primary_that_answers_only_with_a_user_tag_still_refuses_the_gate(tmp_path: Path) -> None:
    """#6240 shape: Hermes sends no `user=` tag, so the primary is unusable even though it answers the control."""
    probes = {"dead/primary:free": SHAPE_REJECT, "live/paid": ANSWER}
    catalog = {"data": [{"id": "dead/primary:free", "context_length": 1048576},
                        {"id": "live/paid", "context_length": 1048576}]}
    assert _run_probe(tmp_path, PRIMARY_DEAD_CHAIN, catalog, probes) == 1
    assert _run_probe(tmp_path, PRIMARY_DEAD_CHAIN, catalog, probes, ("--report",)) == 0


def test_the_report_of_a_dead_primary_prints_and_exits_zero(tmp_path: Path, capsys) -> None:
    probes = {"dead/primary:free": NOT_FOUND, "live/paid": ANSWER}
    rc = _run_probe(tmp_path, PRIMARY_DEAD_CHAIN, PRIMARY_DEAD_CATALOG, probes, ("--report",))
    assert rc == 0
    out = capsys.readouterr().out
    assert "FINDING: dead/primary:free (model.default): dead hop" in out
