# `-np` derived from the KV budget (issue #5921)

**Verified against:** OpenSpec change `parallel-slot-derivation`, capability
`serving-parameters`, requirement "The parallel-sequence count is derived from the KV
budget" (4 scenarios). Issue #5921, split out of the llama.cpp serving-flag audit #91
(gap 2.5).

## What was measured first

At `origin/main` `60e9f3aee3a71b8f68487adbd9c93f87ecff7e41`, `scripts/llgenie_serve.py`
chose the parallel slots with `1 if nextn_layers else (2 if size_gb < 10 else 1)` - a
model-size threshold that never looked at the card, the weights or the KV cost the launch
had already computed.

## Decision

`parallel_slots(meta, ctx, card_bytes, quant)` is now the source of the flag: an operator
override (`LLGENIE_PARALLEL`, legacy `LLAMA_PARALLEL_SLOTS`) wins; otherwise an MTP model
is single-stream (rule 5), and any other model gets 2 only when the weights plus two
sequences' KV caches plus the reserve fit on the card. The count never drops below 1.

One existing test asserted the old threshold (`big model => 1 slot`). It was re-anchored
to the derivation: a 24 GB model with a 4096-token context on a 64 GB card has room for
two KV caches, so the flag is 2. That is a MODIFIED requirement in the spec, not a
weakened test - the assertion is now a stated arithmetic fact, not a coincidence of a
constant.

## Status

`tests/test_llgenie_serve.py`: 249 passed (6 new `parallel_slots` tests). Awaiting the PR
and its CI verdict. Related open lanes: #5925 (one memory reserve) lands the same idea for
the fit gate; #5922, #5923 and #5924 are the remaining audit gaps.
