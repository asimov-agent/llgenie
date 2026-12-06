# Tasks

- [x] Measure the request shape the Portal accepts (no tags → 400 "missing tags", Hermes's own tag set → 400 "missing user tag", plus a `user=` tag → 200) — proven by the live probe recorded in the issue body.
- [x] Declare `providers.nous-portal` with `extra_body.tags` in `agents/hermes-base-config.yaml` and point every Nous hop at it — `make check-agent-model` rc 0.
- [x] Make `scripts/apply_hermes_base_config.py` own and land the portal provider in the global home and every `llgenie-*` profile — `make apply-hermes-base-config --home <scratch home>` rc 0, `providers.nous-portal` present in the written config.
- [x] Add the referee rules to `scripts/agent_model_pin.py` (provider name on every hop, a `user=` tag on the provider entry) — `make check-agent-model` rc 0.
- [x] Write `scripts/portal_request_shape.py` with the report/check split and wire `portal-tags-report` and `check-portal-tags` into `mk/gates.mk`, the Makefile `.PHONY` block, `scripts/ci_unit.py`, `scripts/issue_bot_gates.py` and `scripts/package-layers.json` — `make check-wiring` rc 0, `make check-package-layers` rc 0.
- [x] Cover the gate with hermetic tests (declaration read, missing identity, hop skipping the provider, empty tags, wire 200, wire 400 shape rejection, wire 404 not a finding, no key skipped, check exit code) — `pytest tests/test_portal_request_shape.py` 9 passed.
- [x] Document both targets in `docs/BOTS.md` and regenerate the index — `make check-docs` rc 0.
- [x] Record the landing in `agent-wiki/` with its `docs/changes.d/` row — `make check-wiki-index` rc 0.
- [x] Run the guard battery: `make lint`, `make check-workflows`, `make check-agent-profiles-ratchet`, `make check-issue-bodies` — all rc 0.
