# Tasks: agent-model-chain-collapse (issue #6359)

- [x] `agents/hermes-base-config.yaml`: the chain collapses to the one live `:free` id
      (`upstage/solar-mini-4-5:free` primary) plus the paid hop
      `deepseek/deepseek-v4-flash-0731` LAST; the `nous-hy4`/`nous-step`/`nous-qwen4max`/
      `nous-solar` aliases, `documented_duplicate_issue` and `catalog_known_absent` are removed.
- [x] `scripts/agent_model_pin.py`: `PRIMARY_ALIAS`/`PRIMARY_MODEL` point at the surviving id,
      and the #3026 documented-duplicate grandfather is dropped with the retired hops.
- [x] `scripts/portal_request_shape.py`, `Makefile` and `docs/ARCHITECTURE.md` describe the
      two-member chain instead of the retired five.
- [x] Update every test that pinned a retired id:
      `tests/test_agent_model_pin.py`, `tests/test_check_agent_model_catalog.py`,
      `tests/test_apply_hermes_base_config.py`, `tests/test_hermes_model_route.py`,
      `tests/test_hermes_smoke.py`, `tests/test_provision_agent_profiles.py`,
      `tests/test_agent_image_profiles_check.py`.
- [x] Prove the referee and the probe at this tree:
      `make check-agent-model` rc=0, `make check-agent-model-chain` rc=0,
      `make chain-probe-report` rc=0.
- [x] Run the affected unit battery in this worktree (137 passed).
- [x] `make openspec-validate NAME=agent-model-chain-collapse` passes.
- [x] Record the landing in `agent-wiki/2026-12-07-agent-model-chain-collapse.md` naming #6359
      and the PR, and rebuild the derived wiki artifacts.
