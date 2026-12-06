# 2026-12-06 — every chain hop carries the identity the Nous Portal requires

Issue #6240. A bot turn fails before a model is chosen when the request the Portal receives carries
no identity. This change names one provider for the whole fleet chain and makes the tag set a gate.

## What was measured

Against `https://inference-api.nousresearch.com/v1/chat/completions` on 2026-12-06:

- a request with no tags → 400 `This request is not valid ... Additional info: missing tags`
- Hermes 0.23.2's own tag set (`product=hermes-agent`, `client=hermes-client-v0.23.2`, and
  `conversation=<session>` when a session id exists, from `agent/portal_tags.py`) → 400
  `missing user tag`
- the identical request plus `user=andy.holst@protonmail.com` → 200, 1 choice

Resolving the fleet chain through Hermes's own runtime (`hermes_cli.runtime_provider.resolve_runtime_provider()`
against the applied base config) returns `request_overrides = {"extra_body": {"tags": [...]}}`, and
the OpenAI-compatible transport merges `extra_body` into the top level of the JSON body — the shape
the endpoint reads.

## Decisions

- The chain keeps ONE home, `agents/hermes-base-config.yaml`. Every Nous hop — the default, its six
  aliases, and the four fallbacks — names provider `nous-portal` instead of `custom`. The bundled
  Hermes `nous` profile is OAuth-only, so the hop stays a custom route; it only gains the tags.
- `scripts/apply_hermes_base_config.py` now owns `providers.nous-portal` and writes it into the
  global home and every `llgenie-*` lane profile, the same way it already lands the chain.
- `scripts/agent_model_pin.py` reddens a hop that skips the portal provider or a provider entry with
  no `user=` identity.
- `make portal-tags-report` prints and exits 0; `make check-portal-tags` exits 1 when no identity is
  declared or the endpoint rejects the shape. A 404 or 402 on the model means the tags were accepted
  and is the chain probe's business (issue #6238), not a tag finding.

## Pitfall found

A `user=` tag naming an identity the account does not recognise 500s (`user=llgenie-fleet` → 500).
The identity has to be a real portal account, which is why the declared tag is the owner's address
and not a fleet label.
