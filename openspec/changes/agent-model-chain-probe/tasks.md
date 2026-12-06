# Tasks: agent-model-chain-probe

- [x] `scripts/agent_model_chain_probe.py` reads the chain home in declaration order and dedupes ids by
  first declaration (proven: `~/llama-gguf-tools/.venv/bin/python3 -m pytest
  tests/test_agent_model_chain_probe.py` rc=0, 19 passed)
- [x] Membership and budget come from `GET /v1/models`, reachability from the chat endpoint (proven:
  `make chain-probe-report` rc=0 printing "5 chain member(s) declared ... the catalog lists 404 model(s)")
- [x] Reachability is measured with the tag set Hermes sends, then retried with the `user=` tag the Portal
  requires (proven: `make check-agent-model-chain` rc=2 printing "answers only once a `user=` tag is
  added; Hermes sends none ... (issue #6240)")
- [x] The gate reddens only when NO declared hop answers the Hermes-shaped request (proven:
  `make check-agent-model-chain` rc=2 with "5 finding(s) and no hop that answers the request Hermes sends:
  the chain is dead, not the image"; `pytest tests/test_agent_model_chain_probe.py` rc=0 covers the
  one-live-hop case)
- [x] A 429/5xx or an unprobeable member is inconclusive, never a dead hop (proven:
  `pytest tests/test_agent_model_chain_probe.py` rc=0, 19 passed including
  `test_a_listed_hop_that_could_not_be_probed_is_not_called_refused`)
- [x] The publish lane runs the gate before the build (proven: `make check-workflows` rc=0 on
  `.github/workflows/publish-agent-image.yml`)
- [x] A portal identity is declared in the chain home (proven: `probe_user_tag` in
  `agents/hermes-base-config.yaml`; `make check-agent-model` rc=0)
- [x] The module is in a package layer (proven: `make check-package-layers` rc=0, "218 modules in 5 groups")
- [x] The targets are documented (proven: `make check-docs` rc=0 after `make bots-targets-index`)
- [x] The lane's owning skill names the two targets (proven: `references/agent-model-chain-probe.md` plus
  the SKILL bullet; `make check-agent-profiles-ratchet` rc=0)
- [x] The change is validated (proven: `NAME=agent-model-chain-probe make -s openspec-validate` rc=0)
- [x] The preflight gates are green on the pushed head (proven: `NAME=agent-model-chain-probe make -s
  lane-preflight` rc=0)
