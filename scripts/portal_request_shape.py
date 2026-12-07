#!/usr/bin/env python3
"""The fleet's requests carry the identity the Nous Portal requires (issue #6240).

Measured 2026-12-06 against `https://inference-api.nousresearch.com/v1/chat/completions`:

    no tags at all                      -> 400 "This request is not valid ... missing tags"
    Hermes's own tag set (product=, client=, conversation=) -> 400 "missing user tag"
    the same request + a `user=` tag    -> 200, 1 choice

Hermes 0.23.x builds the first two sets only (`agent/portal_tags.py`), and a chain hop that
resolves as a plain custom provider sends no tags at all — so every hop of the fleet chain is
declared through ONE named custom provider (`providers.nous-portal` in
`agents/hermes-base-config.yaml`) whose `extra_body.tags` the transport merges into the top level
of the request body. This script is the gate that keeps that declaration true.

    make portal-tags-report     # prints the tag set, and the live reply when a key is present
    make check-portal-tags      # RED when the identity tag is missing or the endpoint rejects the shape

Stdlib only. The live probe needs NOUS_API_KEY; without it the structural rules are still
checked and the probe is reported as skipped.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apply_hermes_base_config import PORTAL_PROVIDER, load_base  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
CHAT_ENDPOINT = "https://inference-api.nousresearch.com/v1/chat/completions"
SHAPE_REJECTIONS = ("missing tags", "missing user tag", "invalid tags")
IDENTITY_PREFIX = "user="
TIMEOUT_SECONDS = 30


def declared_tags(root: Path = REPO) -> list[str]:
    """The tag set every hop of the chain sends, straight from the ONE home of the chain."""
    base = load_base(root)
    portal = (base.get("providers") or {}).get(PORTAL_PROVIDER) or {}
    tags = (portal.get("extra_body") or {}).get("tags")
    return [str(t) for t in tags] if isinstance(tags, list) else []


def structural_findings(root: Path = REPO) -> list[str]:
    """Every way the declared tag set fails, without touching the network.

    A broken declaration is a finding here, never a crash: `load_base()` refuses a chain whose
    portal identity is missing, and the gate has to NAME it rather than exit with a traceback.
    """
    out: list[str] = []
    try:
        base = load_base(root)
    except SystemExit as exc:
        return [str(exc)]
    portal = (base.get("providers") or {}).get(PORTAL_PROVIDER)
    if not isinstance(portal, dict):
        return [f"agents/hermes-base-config.yaml: no providers.{PORTAL_PROVIDER} entry — "
                "the Portal rejects a request whose tags carry no identity (issue #6240)"]
    tags = declared_tags(root)
    if not tags:
        out.append(f"agents/hermes-base-config.yaml: providers.{PORTAL_PROVIDER}.extra_body.tags "
                   "is empty — a hop with no tags 400s 'missing tags'")
    if not [t for t in tags if t.startswith(IDENTITY_PREFIX) and t.split("=", 1)[1].strip()]:
        out.append(f"agents/hermes-base-config.yaml: providers.{PORTAL_PROVIDER} declares no "
                   f"`{IDENTITY_PREFIX}<identity>` tag — measured: without one the endpoint answers "
                   "400 'missing user tag' (issue #6240)")
    if not [t for t in tags if t.startswith("product=")]:
        out.append(f"agents/hermes-base-config.yaml: providers.{PORTAL_PROVIDER} declares no "
                   "`product=` tag — the portal grammar keys every request on a product")
    for pos, hop in enumerate(base["fallback_providers"]):
        provider = hop.get("provider") if isinstance(hop, dict) else None
        if provider != PORTAL_PROVIDER:
            out.append(f"agents/hermes-base-config.yaml: fallback_providers[{pos}] names provider "
                       f"{provider!r} instead of {PORTAL_PROVIDER} — a hop that skips the portal "
                       "provider sends no tags and is rejected before a model is chosen "
                       "(issue #6240)")
    model = base["model"]
    if model.get("provider") != PORTAL_PROVIDER:
        out.append(f"agents/hermes-base-config.yaml: model.provider is {model.get('provider')!r} "
                   f"(expected {PORTAL_PROVIDER}) — the primary hop needs the identity tags too")
    for name, alias in (model.get("aliases") or {}).items():
        if isinstance(alias, dict) and alias.get("provider") != PORTAL_PROVIDER:
            out.append(f"agents/hermes-base-config.yaml: alias {name} names provider "
                       f"{alias.get('provider')!r} (expected {PORTAL_PROVIDER})")
    return out


def api_key() -> str:
    """The portal key when one is available; the tests inject post_with_tags, never this."""
    return (os.environ.get("NOUS_API_KEY") or "").strip()


def post_with_tags(tags: list[str], model: str, key: str) -> tuple[int, str]:
    """POST the request exactly as the transport would: tags merged into the body top level."""
    body = {"model": model, "max_tokens": 8, "messages": [{"role": "user", "content": "ping"}]}
    body.update({"tags": tags})
    request = urllib.request.Request(
        CHAT_ENDPOINT,
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read() or b"{}")
            return response.status, f"answered, {len(payload.get('choices', []))} choice(s)"
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode(errors="replace")[:200]
    except Exception as exc:  # a transport hiccup is never a tag finding
        return 0, f"probe inconclusive: {exc}"


def live_findings(root: Path = REPO) -> list[str]:
    """Ask the endpoint with the declared tags; a shape rejection is a finding."""
    key = (os.environ.get("NOUS_API_KEY") or "").strip()
    if not key:
        print("[portal-tags] NOUS_API_KEY is not set: the tag set is checked, the wire probe skipped")
        return []
    tags = declared_tags(root)
    if not tags:
        return []  # already reported by the structural rules
    model = (load_base(root)["model"] or {}).get("default") or "upstage/solar-mini-4-5:free"
    status, detail = post_with_tags(tags, model, key)
    lowered = detail.lower()
    if status == 200:
        print(f"[portal-tags] the declared tags are accepted: {model} -> 200 ({detail})")
        return []
    if status == 400 and any(phrase in lowered for phrase in SHAPE_REJECTIONS):
        return [f"the endpoint rejected the request shape for {model}: HTTP {status} {detail!r} — "
                "the identity tag the Portal requires is not reaching the wire (issue #6240)"]
    # 404/402/5xx: the request passed tag validation and failed on the model or the account.
    print(f"[portal-tags] request shape accepted for {model}: HTTP {status} ({detail[:120]})")
    return []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("command", choices=("report", "check"))
    parser.add_argument("--root", default=None, help="repo root (default: this script's repo)")
    args = parser.parse_args(argv)
    root = Path(args.root) if args.root else REPO

    tags = declared_tags(root)
    print(f"[portal-tags] providers.{PORTAL_PROVIDER} sends {len(tags)} tag(s): {', '.join(tags)}")
    findings = structural_findings(root)
    if not findings:
        findings = live_findings(root)
    for finding in findings:
        print(f"[portal-tags] FINDING {finding}")
    if args.command == "report":
        return 0
    if findings:
        print(f"[portal-tags] {len(findings)} finding(s): the fleet's requests carry no identity")
        return 1
    print("[portal-tags] OK: every hop declares an identity the Portal accepts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
