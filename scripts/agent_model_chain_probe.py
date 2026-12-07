#!/usr/bin/env python3
"""agent_model_chain_probe — ask the endpoint whether the chain the fleet boots can answer (issue #6238).

Why this exists: `agents/hermes-base-config.yaml` is the ONE home of the fleet's model chain (issue #2929),
and `make hermes-smoke` in the `publish-agent-image` lane is the only place the chain is exercised. When a
hop stops answering, the smoke's whole report is `[hermes-smoke] FAIL: hermes exited 2` plus Hermes's own
"No reply: every provider in the fallback chain kept failing over" line - measured on `main` in runs
47642462109, 47638397384, 47633632331 and 47631149543. That says the agent did not answer. It does not say
WHICH hop is dead, why, or that the image itself is fine.

The probe runs BEFORE the image is built: one line per declared member of the chain - the id, where it is
declared, whether the catalog lists it, its published budget, and what the endpoint returned to the request
Hermes actually sends - then a verdict. `make chain-probe-report` prints and always exits 0;
`make check-agent-model-chain` exits 1 when the hop the fleet boots on - the member declared at
`model.default` - does not answer the Hermes-shaped request (issue #6380), and also when NO declared hop
answers. A dead hop in the middle or at the end of the chain is printed as a finding but is not fatal: the
chain can still run on its fallbacks. Measured before this rule existed (run 47750766316, job
146402852668): the gate reported "4 finding(s), but 1 hop(s) answer ... the chain runs" and went green,
and three steps later `make hermes-smoke` died with "custom didn't answer after 3 attempts".

Two authorities, measured:
  * membership and budget: `GET /v1/models` needs no auth header (issue #2930, measured 2026-11-19).
  * reachability: one minimal `POST /v1/chat/completions` per member, with the tag set Hermes itself
    builds (`agent/portal_tags.py::nous_portal_tags`). The Portal 400s "missing user tag" for that set
    (measured 2026-12-06T12:15Z, issue #6240), so the probe asks a second time with the portal identity
    from `--user-tag` / `LLGENIE_PROBE_USER_TAG` / `model.probe_user_tag`. An id that answers only with
    that tag is a SHAPE finding, not a live hop: Hermes would still 400 on it. Without an identity the
    control request cannot be sent and reachability is inconclusive.

Exit codes:
  0  the PRIMARY hop answers the request Hermes sends (findings may still be printed)
  1  the primary hop does not answer, or no declared hop answers: the chain the fleet boots on is
     dead, not the image
  2  the chain declares no ids: the probe would pass vacuously, so it refuses to

Stdlib only. `--catalog` and `--probe-results` inject saved payloads so the verdicts are testable
hermetically while the lane itself keeps hitting the live endpoint (issue #1688: real API tests, no mocks
in CI).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

REPO_ROOT = HERE.parent
CONFIG_PATH = REPO_ROOT / "agents" / "hermes-base-config.yaml"
CATALOG_URL = "https://inference-api.nousresearch.com/v1/models"
CHAT_URL = "https://inference-api.nousresearch.com/v1/chat/completions"
USER_AGENT = "llgenie-agent-model-chain-probe/1.0 (issue #6238)"
KEY_ENV = "NOUS_API_KEY"
TAG_ENV = "LLGENIE_PROBE_USER_TAG"
PROBE_PROMPT = "reply with the word OK"
#: The tag set Hermes 0.23.2 sends: `agent/portal_tags.py::nous_portal_tags` builds `product=hermes-agent`
#: + `client=hermes-client-v<version>` (`conversation=` only when a session id exists), and
#: `plugins/model-providers/nous/__init__.py:26` puts it in the body. No `user=` tag appears anywhere -
#: the reason the Portal 400s (issue #6240).
HERMES_TAGS = ["product=hermes-agent", "client=hermes-client-v0.23.2"]
#: A transport hiccup is not a verdict about the chain: a member that 429s, 5xxs or times out is reported,
#: never called dead.
INCONCLUSIVE = (429, 500, 502, 503, 504)


def load_chain(config_path: Path = CONFIG_PATH) -> tuple[list[dict], str]:
    """The chain in declaration order: primary, then every alias, then the fallback list.

    Each entry is `{"model": id, "sources": [where it is declared], "budgets": [context_window...],
    "tracked": issue number if model.catalog_known_absent grandfathers it}`. Ids are deduped by first
    declaration so one id is asked once and reported with every source that names it.
    """
    try:
        import yaml  # noqa: PLC0415  (lazy, as in apply_hermes_base_config.py)
    except ImportError as exc:  # pragma: no cover - the lane image has PyYAML
        raise SystemExit(f"[chain-probe] PyYAML is required to read {config_path} ({exc})")
    doc = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise SystemExit(f"[chain-probe] {config_path} does not parse to a mapping")

    model = doc.get("model") or {}
    tracked = {str(k): int(v) for k, v in (model.get("catalog_known_absent") or {}).items()}
    members: list[dict] = []
    seen: dict[str, dict] = {}

    def add(entry: dict, source: str) -> None:
        mid = entry.get("model") or entry.get("default")
        if not mid:
            return
        mid = str(mid)
        budget = entry.get("context_window")
        if mid in seen:
            seen[mid]["sources"].append(source)
            if budget is not None:
                seen[mid]["budgets"].append(int(budget))
            return
        slot = {"model": mid, "sources": [source],
                "budgets": [int(budget)] if budget is not None else [], "tracked": tracked.get(mid)}
        seen[mid] = slot
        members.append(slot)

    add(model, "model.default")
    for name, alias in (model.get("aliases") or {}).items():
        add(alias, f"alias {name}")
    for index, entry in enumerate(doc.get("fallback_providers") or []):
        add(entry if isinstance(entry, dict) else {"model": entry}, f"fallback_providers[{index}]")
    if not members:
        raise SystemExit(f"[chain-probe] {config_path} declares no model ids - refusing to pass vacuously")
    return members, str(model.get("probe_user_tag") or "")


def primary_member(members: list[dict]) -> dict:
    """The hop the fleet boots on: the member declared at `model.default` (issue #6380).

    A config that names no `model.default` still declares a chain, so the first declared member is the
    primary by position - never a silent pass.
    """
    for member in members:
        if "model.default" in member["sources"]:
            return member
    return members[0]


def request(url: str, key: str | None = None, payload: dict | None = None) -> dict:
    """GET/POST and parse JSON. A 4xx is parsed (it IS the verdict); a transport failure is not."""
    headers = {"User-Agent": USER_AGENT, "Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    body = json.dumps(payload).encode() if payload is not None else None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers, data=body), timeout=30) as resp:
            return {"status": resp.status, **json.loads(resp.read() or "{}")}
    except urllib.error.HTTPError as exc:
        raw = exc.read() or b""
        try:
            parsed = json.loads(raw or "{}")
        except json.JSONDecodeError:
            parsed = {"message": raw.decode(errors="replace").strip()[:200] or f"HTTP {exc.code}"}
        return {"status": exc.code, **parsed}
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise SystemExit(f"[chain-probe] {url} could not be read ({exc})")


def catalog_from(payload: dict) -> dict[str, int]:
    data = payload.get("data")
    if not isinstance(data, list) or not data:
        raise SystemExit("[chain-probe] the catalog payload carries no `data` list")
    return {str(m["id"]): int(m.get("context_length") or 0) for m in data}


def probe_payload(model: str, tags: list[str]) -> dict:
    """The request shape the probe sends, in one function so a test can assert it verbatim."""
    return {"model": model,
            "messages": [{"role": "user", "content": PROBE_PROMPT}],
            "tags": tags}


def _reply(body: dict, prefix: str) -> dict:
    return {f"{prefix}_status": int(body.get("status") or 0),
            f"{prefix}_answered": bool(body.get("choices")),
            f"{prefix}_code": str(body.get("code") or ""),
            f"{prefix}_message": str(body.get("message") or "")}


def probe_member(model: str, key: str, user_tag: str, url: str = CHAT_URL) -> dict:
    """Ask as Hermes asks; only then ask again with the identity tag Hermes omits.

    The first reply is the one that matters - it is the request the smoke would send. The second is the
    control that separates "this id is gone" from "this id is alive but the client's tag set is rejected"
    (issue #6240). Without an identity the control request cannot be sent at all.
    """
    probe = _reply(request(url, key=key, payload=probe_payload(model, HERMES_TAGS)), "hermes")
    probe["model"] = model
    if user_tag and not probe["hermes_answered"]:
        probe.update(_reply(request(url, key=key, payload=probe_payload(model, [f"user={user_tag}"] + HERMES_TAGS)),
                           "tagged"))
    return probe


def member_status(member: dict, catalog: dict[str, int], probe: dict | None) -> dict:
    """One member's measured state: listed, answered as Hermes asks, and can the chain run on it?

    A hop is `live` when the Hermes-shaped request answered, or when the catalog lists it and the probe
    could not be run at all (no key, no identity, a 5xx): membership is the strongest evidence available
    then. A hop that answers only after the identity tag is added is NOT live - Hermes would still 400 on
    it. Budgets are checked only against a published length.
    """
    published = catalog.get(member["model"])
    hermes_answered = bool(probe and probe.get("hermes_answered"))
    hiccup = bool(probe) and probe.get("hermes_status") in INCONCLUSIVE
    inconclusive = not probe or hiccup
    return {"listed": published is not None, "published": published,
            "answered": hermes_answered, "hiccup": hiccup, "inconclusive": inconclusive,
            "shape_rejected": bool(probe) and bool(probe.get("tagged_answered")) and not hermes_answered,
            "live": hermes_answered or (published is not None and inconclusive),
            "budgets_wrong": [b for b in dict.fromkeys(member["budgets"])
                              if published is not None and b != published]}


def _reason(probe: dict | None, prefix: str) -> str:
    if not probe:
        return "never probed"
    return probe.get(f"{prefix}_code") or probe.get(f"{prefix}_message") or f"HTTP {probe[f'{prefix}_status']}"


def verdict(members: list[dict], catalog: dict[str, int],
            probes: dict[str, dict]) -> tuple[list[str], list[str]]:
    """Return (findings, live_ids): one line per defect, plus every hop Hermes can actually run on.

    A hop the endpoint has no such id for is a dead hop, grandfathered or not. A hop listed in the catalog
    but refused is named with the endpoint's own reason. A hop that answers only with the identity tag is a
    request-shape defect: the id is alive, the client's tag set is not (issue #6240). A 429/5xx is a
    transport hiccup: printed, never a finding, never a verdict.
    """
    findings: list[str] = []
    live: list[str] = []
    for member in members:
        model = member["model"]
        where = ", ".join(member["sources"])
        probe = probes.get(model)
        state = member_status(member, catalog, probe)
        if state["live"]:
            live.append(model)
        for budget in state["budgets_wrong"]:
            findings.append(f"{model} ({where}): declares context_window {budget}, the catalog "
                            f"publishes {state['published']} - the declared budget is wrong")
        if state["hiccup"]:
            print(f"[chain-probe] {model}: transport hiccup "
                  f"({probe.get('hermes_status')}), inconclusive - not a finding")
            continue
        if state["shape_rejected"]:
            findings.append(f"{model} ({where}): answers only once a `user=` tag is added; Hermes sends "
                            f"none ({_reason(probe, 'hermes')}) - the id is alive, the request shape is "
                            "rejected (issue #6240)")
            continue
        if not state["listed"]:
            if state["answered"]:
                findings.append(f"{model} ({where}): answers, but the catalog does not list it - "
                                "a live hop whose budget cannot be checked against the catalog")
                continue
            tracked = member.get("tracked")
            note = (f" (the absence is grandfathered as #{tracked}, which does not revive the hop)"
                    if tracked else "")
            findings.append(f"{model} ({where}): dead hop - the catalog has no such id "
                            f"({_reason(probe, 'hermes')}){note}")
        elif not state["answered"] and not state["inconclusive"]:
            findings.append(f"{model} ({where}): listed in the catalog but refused "
                            f"({_reason(probe, 'hermes')})")
    return list(dict.fromkeys(findings)), live


def render(members: list[dict], catalog: dict[str, int], probes: dict[str, dict],
           findings: list[str], live: list[str], primary: dict | None = None) -> None:
    primary = primary or primary_member(members)
    print(f"[chain-probe] {len(members)} chain member(s) declared in agents/hermes-base-config.yaml; "
          f"the catalog lists {len(catalog)} model(s); the fleet boots on {primary['model']} "
          f"(declared at {', '.join(primary['sources'])})")
    for member in members:
        model = member["model"]
        probe = probes.get(model) or {}
        state = member_status(member, catalog, probe)
        budget = "/".join(str(b) for b in member["budgets"]) or "no declared budget"
        if state["answered"]:
            reply = "answered as Hermes asks"
        elif state["hiccup"]:
            reply = f"transport hiccup ({probe.get('hermes_status')})"
        elif state["shape_rejected"]:
            reply = f"400 as Hermes asks ({_reason(probe, 'hermes')}), answered with a user tag"
        elif probe:
            reply = f"no reply ({probe.get('hermes_status')})"
        else:
            reply = "not probed"
        print(f"  {model}: {'in catalog' if state['listed'] else 'NOT in catalog'} ({budget}) -> {reply}")
    for finding in findings:
        print(f"FINDING: {finding}")
    if not live:
        print(f"[chain-probe] {len(findings)} finding(s) and no hop that answers the request Hermes "
             "sends: the chain is dead, not the image")
    elif primary["model"] not in live:
        print(f"[chain-probe] {len(live)} hop(s) answer as Hermes asks, but the PRIMARY hop "
             f"{primary['model']} does not: the fleet boots on it, so the gate refuses the chain "
             "(issue #6380)")
    elif findings:
        print(f"[chain-probe] {len(findings)} finding(s), but the primary hop answers as Hermes asks: "
             "the chain boots, its dead fallbacks are not fatal")
    else:
        print("[chain-probe] every chain member is listed, budget-matched and answered: the chain is live")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="probe every member of the fleet's model chain (issue #6238)")
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    parser.add_argument("--catalog-url", default=CATALOG_URL)
    parser.add_argument("--chat-url", default=CHAT_URL)
    parser.add_argument("--catalog", type=Path, default=None,
                        help="read the catalog payload from this JSON file instead of the network")
    parser.add_argument("--probe-results", type=Path, default=None,
                        help="read {id: {hermes_status, hermes_answered, ...}} from this file instead of POSTing")
    parser.add_argument("--user-tag", default=None, help="the portal identity the control request asks as")
    parser.add_argument("--report", action="store_true", help="print the census and always exit 0")
    args = parser.parse_args(argv)

    members, config_user_tag = load_chain(args.config)
    if args.catalog:
        catalog = catalog_from(json.loads(args.catalog.read_text(encoding="utf-8")))
    else:
        catalog = catalog_from(request(args.catalog_url))

    key = os.environ.get(KEY_ENV, "")
    user_tag = args.user_tag or os.environ.get(TAG_ENV) or config_user_tag

    if args.probe_results:
        probes = {str(k): v for k, v in json.loads(args.probe_results.read_text(encoding="utf-8")).items()}
    elif not key:
        print(f"[chain-probe] {KEY_ENV} is not set: membership is still measured, reachability is "
            "inconclusive", file=sys.stderr)
        probes = {}
    elif not user_tag:
        print(f"[chain-probe] no portal identity for the control request (set {TAG_ENV} or "
            "model.probe_user_tag): reachability is inconclusive", file=sys.stderr)
        probes = {}
    else:
        probes = {m["model"]: probe_member(m["model"], key, user_tag, args.chat_url) for m in members}

    findings, live = verdict(members, catalog, probes)
    primary = primary_member(members)
    render(members, catalog, probes, findings, live, primary)
    if args.report:
        return 0
    return 0 if primary["model"] in live else 1


if __name__ == "__main__":
    sys.exit(main())
