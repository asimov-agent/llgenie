# 2026-12-07: the fleet model chain collapses to the two ids the catalog still serves (#6359, PR #6361)

**Verified against the spec.** `openspec/changes/agent-model-chain-collapse/` (proposal, spec with four
Given/When/Then scenarios, tasks) validates: `NAME=agent-model-chain-collapse make -s openspec-validate`
rc 0. `make -s check-agent-model` rc 0 and `make -s check-agent-model-catalog` rc 0 on this tree:
`member upstage/solar-mini-4-5:free: listed; budget 524288 matches published context_length 524288`,
`member deepseek/deepseek-v4-flash-0731: listed; budget 1048576 matches published context_length 1048576`.

**Decision.** The chain declared in `agents/hermes-base-config.yaml` (issue #2929) is built on ids the
Nous catalog stopped publishing. Reading `https://inference-api.nousresearch.com/v1/models` on 2026-12-07
returns 404 models and exactly one `:free` id — `upstage/solar-mini-4-5:free` (524288, tools supported).
`meituan/longcat-2.5:free` 404s "This model is no longer available"; `tencent/hy4-flash:free` 404s "This
model's free period has ended"; `stepfun/step-3.7-flash:free` 404s "This model is no longer free";
`upstage/solar-mini4:free` is listed but the Portal 400s the Hermes-shaped request "missing user tag"
(issue #6240). No `:free` id publishes a context_length >= 1048576, so a five-hop chain could only be
rebuilt by putting a paid hop in a non-last position, which the chain rule forbids. The owner's call
(2026-12-07) is therefore a **collapse**: `upstage/solar-mini-4-5:free` primary,
`deepseek/deepseek-v4-flash-0731` LAST, dead aliases removed rather than grandfathered.

**Measured on the tree.** `scripts/agent_model_pin.py` moves `PRIMARY_ALIAS`/`PRIMARY_MODEL` to
`nous-solar`/`upstage/solar-mini-4-5:free`; the #3026 documented-duplicate clause is deleted with the
retired hops. `make check-agent-model-chain` reports "2 chain member(s) declared ... every chain member
is listed, budget-matched and answered: the chain is live". The chain test battery
(`test_agent_model_pin`, `test_check_agent_model_catalog`, `test_apply_hermes_base_config`,
`test_hermes_model_route`, `test_hermes_smoke`, `test_provision_agent_profiles`,
`test_agent_image_profiles_check`) runs 137 passed.

**Status.** PR #6361 opened for issue #6359. The boot proof inside the published agent image cannot be run on
the host — `make agent-image-profiles-check` and `make hermes-smoke` refuse without `NOUS_API_KEY` — so
it is filed as its own issue, #6360, and read back with `make post-merge-live-check` after the merge.

## Links

The chain this note retires is described in [[2026-11-19-hermes-model-chain-2929]]; the
probe that first measured the dead hops is [[2026-12-06-agent-model-chain-probe]], and the
catalog gate that filed it is [[2026-11-28-agent-model-catalog-verification-3087]].
