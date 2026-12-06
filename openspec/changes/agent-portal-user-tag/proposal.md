## Why

The Nous Portal 400s a chat request whose tag set carries no identity. Measured 2026-12-06 against
`https://inference-api.nousresearch.com/v1/chat/completions`: no tags → 400 "missing tags"; Hermes
0.23.x's own set (`product=`, `client=`, `conversation=` from `agent/portal_tags.py`) → 400
"missing user tag"; the identical request plus a `user=<identity>` tag → 200 with 1 choice. Hermes
never sends a `user=` tag, and a chain hop that resolves as a plain custom provider sends no tags at
all — so every leg of the fleet chain is rejected before a model is even chosen (issue #6240).

## What Changes

- Every hop of the fleet model chain (the default, its aliases, and the fallback list) resolves
  through ONE named custom provider, `providers.nous-portal`, declared in
  `agents/hermes-base-config.yaml`, whose `extra_body.tags` the transport merges into the top level
  of the request body.
- `scripts/apply_hermes_base_config.py` owns that provider entry and lands it into the global Hermes
  home and every `llgenie-*` lane profile, alongside the chain it already writes.
- `scripts/agent_model_pin.py` refuses a chain whose hops do not name the portal provider, or whose
  provider entry declares no `user=` identity.
- Two new gates: `make portal-tags-report` (prints the declared tag set and the live reply when a
  key is present, always exits 0) and `make check-portal-tags` (RED when no identity is declared or
  the endpoint rejects the request shape).

## Not covered

- Choosing the model ids the endpoint actually answers is the re-pin work item, issue #6237.
