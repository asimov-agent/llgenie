# Proposal: prove the memory reserve through the emitted launch argv

## Why

Issue #5925 (landed by PR #5926, squash `040219b52`) made `reserve_bytes()` the single
source of "how much memory must stay free" for the fit gate and the three budget call
sites. Every proof tick behind it measures the *helper*: `gpu_offload_layers`,
`kv_quant_for`, `context_kv_budget_bytes`. Nothing measures the argv that
`llgenie_serve.main` actually hands to `llama-server`, so a reserve that is right in the
helper can still be wrong in the launch - and it was: the first version of the half-pool
clamp let the clamp undercut the floor, and the mocked launches on a 2 GiB card asked
for 5 of 65 layers before the floor was restored. A helper-only proof cannot catch that
class of regression.

## What changes

- Add one hermetic end-to-end test that drives `llgenie_serve.main` with a fake
  `llama-server` on a 2 GiB card holding a 5.93 GB, 65-layer Prism packing and asserts
  the emitted argv carries `-ngl 0`.
- Add the matching GIVEN/WHEN/THEN scenario to the serving-memory requirement, so the
  spec names the argv as an observable, not just the helper return value.

## Not covered

The remaining gaps of the serving-flag audit are already their own issues
(https://github.com/asimov-agent/llgenie/issues/5921,
https://github.com/asimov-agent/llgenie/issues/5922,
https://github.com/asimov-agent/llgenie/issues/5923,
https://github.com/asimov-agent/llgenie/issues/5924). Nothing in this change touches
engine images or live inference servers.
