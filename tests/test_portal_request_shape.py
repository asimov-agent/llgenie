#!/usr/bin/env python3
"""The portal identity gate (issue #6240): the tags reach the wire or the lane is red.

All cases are hermetic: the config is a fixture tree and the network probe is injected, never
called. The real endpoint was measured separately on 2026-12-06 (see the module docstring of
scripts/portal_request_shape.py).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from portal_request_shape import declared_tags, live_findings, main, structural_findings  # noqa: E402

GOOD = """
model:
  default: nous/primary:free
  provider: nous-portal
  base_url: https://inference-api.nousresearch.com/v1
  key_env: NOUS_API_KEY
  max_tokens: 16000
  context_window: 1048576
  aliases:
    nous-primary:
      model: nous/primary:free
      provider: nous-portal
      base_url: https://inference-api.nousresearch.com/v1
      key_env: NOUS_API_KEY
      max_tokens: 16000
      context_window: 1048576
providers:
  nous-portal:
    base_url: https://inference-api.nousresearch.com/v1
    key_env: NOUS_API_KEY
    api_mode: chat_completions
    extra_body:
      tags:
        - product=llgenie-fleet
        - client=hermes-client-v0.23.2
        - user=someone@example.com
fallback_providers:
  - provider: nous-portal
    model: nous/second:free
    base_url: https://inference-api.nousresearch.com/v1
    key_env: NOUS_API_KEY
auxiliary:
  goal_judge:
    model: nous/judge:free
    base_url: https://inference-api.nousresearch.com/v1
    key_env: NOUS_API_KEY
    fallback_chain:
      - nous/judge:free
"""


def tree(config: str) -> Path:
    root = Path("/tmp/portal-tags-fixture")
    root.mkdir(parents=True, exist_ok=True)
    agents = root / "agents"
    agents.mkdir(parents=True, exist_ok=True)
    (agents / "hermes-base-config.yaml").write_text(config)
    return root


def test_the_declared_tag_set_is_read_from_the_one_home_of_the_chain():
    root = tree(GOOD)
    tags = declared_tags(root)
    assert tags == ["product=llgenie-fleet", "client=hermes-client-v0.23.2",
                    "user=someone@example.com"]
    assert structural_findings(root) == []


def test_a_chain_without_the_identity_tag_is_a_finding():
    root = tree(GOOD.replace("        - user=someone@example.com\n", ""))
    findings = structural_findings(root)
    assert any("user=" in f for f in findings), findings


def test_a_hop_that_skips_the_portal_provider_is_a_finding():
    root = tree(GOOD.replace("  - provider: nous-portal\n    model: nous/second:free",
                            "  - provider: custom\n    model: nous/second:free"))
    findings = structural_findings(root)
    assert any("fallback_providers[0]" in f for f in findings), findings


def test_a_provider_entry_with_no_tags_at_all_is_a_finding():
    root = tree(GOOD.replace("    extra_body:\n      tags:\n        - product=llgenie-fleet\n"
                            "        - client=hermes-client-v0.23.2\n"
                            "        - user=someone@example.com\n", ""))
    findings = structural_findings(root)
    assert any("extra_body.tags" in f for f in findings), findings


def _with_key(fn):
    """The wire probe only runs when a key is present, so the fixture supplies one."""
    import os

    saved = os.environ.get("NOUS_API_KEY")
    os.environ["NOUS_API_KEY"] = "fixture-key"
    try:
        return fn()
    finally:
        if saved is None:
            os.environ.pop("NOUS_API_KEY", None)
        else:
            os.environ["NOUS_API_KEY"] = saved


def test_a_200_from_the_wire_is_no_finding():
    import portal_request_shape

    original = portal_request_shape.post_with_tags
    portal_request_shape.post_with_tags = lambda tags, model, key: (200, "answered, 1 choice(s)")
    try:
        assert _with_key(lambda: live_findings(tree(GOOD))) == []
    finally:
        portal_request_shape.post_with_tags = original


def test_a_shape_rejection_on_the_wire_is_a_finding():
    import portal_request_shape

    original = portal_request_shape.post_with_tags
    portal_request_shape.post_with_tags = lambda tags, model, key: (
        400, '{"message":"This request is not valid. Additional info: missing user tag"}')
    try:
        findings = _with_key(lambda: live_findings(tree(GOOD)))
        assert len(findings) == 1 and "identity tag" in findings[0], findings
    finally:
        portal_request_shape.post_with_tags = original


def test_a_model_level_404_is_not_a_tag_finding():
    import portal_request_shape

    original = portal_request_shape.post_with_tags
    portal_request_shape.post_with_tags = lambda tags, model, key: (
        404, '{"message":"This model is no longer available"}')
    try:
        assert _with_key(lambda: live_findings(tree(GOOD))) == []
    finally:
        portal_request_shape.post_with_tags = original


def test_no_key_means_the_wire_probe_is_skipped_not_failed():
    import os
    import portal_request_shape

    saved = os.environ.pop("NOUS_API_KEY", None)

    original = portal_request_shape.post_with_tags
    portal_request_shape.post_with_tags = lambda tags, model, key: (400, "missing tags")
    try:
        assert main(["report", "--root", str(tree(GOOD))]) == 0
    finally:
        portal_request_shape.post_with_tags = original
        if saved is not None:
            os.environ["NOUS_API_KEY"] = saved


def test_check_returns_zero_on_a_declared_identity():
    assert main(["check", "--root", str(tree(GOOD))]) == 0
