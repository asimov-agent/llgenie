## Why

`make hermes-smoke` in the `publish-agent-image` lane is red on `main` (run 47754460260,
`[hermes-smoke] FAIL: hermes exited 2`), and the lane's own probe names the cause: four of the five
ids in `agents/hermes-base-config.yaml` are no longer in the live Nous catalog. Measured
2026-12-07 against `https://inference-api.nousresearch.com/v1/models` (404 models):

- `meituan/longcat-2.5:free` — 404 "This model is no longer available" (grandfathered as #3087)
- `tencent/hy4-flash:free` — 404 "This model's free period has ended. To continue using Hy4 Flash,
  switch to `tencent/hy4-flash`"
- `stepfun/step-3.7-flash:free` — 404 "This model is no longer free. To continue using Step 3.7
  Flash, switch to `stepfun/step-3.7-flash`"
- `upstage/solar-mini4:free` — listed, but the Portal 400s the Hermes-shaped request

Exactly one `:free` id remains in the catalog: `upstage/solar-mini-4-5:free` (published
`context_length` 524288), plus the paid `deepseek/deepseek-v4-flash-0731` (1048576), which answers
as Hermes asks.

The chain therefore cannot keep its five-hop shape: the owner directive (2026-11-19, issue #2929)
says Nous FREE models first and the paid deepseek LAST, and the only free id left is one. Filling
the freed slots with the paid `tencent/hy4-flash` / `stepfun/step-3.7-flash` ids would put paid
models before the last hop, which is exactly the rule the pin referee enforces. So the chain
collapses to two hops instead of growing paid hops in the middle.

## What Changes

- `agents/hermes-base-config.yaml` declares ONE free primary, `upstage/solar-mini-4-5:free`, with
  the paid `deepseek/deepseek-v4-flash-0731` as its single, LAST fallback. The four retired ids are
  removed from `model.default`, `model.aliases`, `fallback_providers` and
  `auxiliary.goal_judge.fallback_chain`.
- `scripts/agent_model_pin.py` moves the primary constant to the live free id and drops the
  grandfather/duplicate machinery the dead hops needed (`documented_duplicate_issue`,
  `catalog_known_absent`) — a chain with no retired hop needs neither.
- `scripts/portal_request_shape.py` stops naming `upstage/solar-mini4:free` as its fallback default.
- The tests that pinned the five-member chain pin the two-member chain instead.

## Out of scope (filed separately)

- Re-scoring which free model is the best primary when the catalog offers more than one `:free` id
  (benchmark/latency ranking) — a separate work item; this change restores a working chain, it does
  not benchmark it.
