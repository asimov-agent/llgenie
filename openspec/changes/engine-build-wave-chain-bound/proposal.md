# Proposal: bound a bump wave by the engine chain, not by the whole wave

## Why

Issue #6178 measured the fleet bump (PR #6152, head `dc989b2791d8bfa9aa889f8331218388a6fb0d92`): a wave
of 27 repinned cells across 14 engines is bounded by
`min(FANOUT_MAX_MINUTES = 240, max(cell budget, sum of ALL wave budgets))` — every cell gets 240
minutes, and the trigger job itself dies at 250 minutes. The wave's real queue is not the wave: a
`push=true` producer queues behind the publishes of **its own engine** (issue #6179), so llama.cpp's
vulkan build waits 330 class minutes and a lone `sglang/cuda` waits 60. Runs 47552279382, 47551342811,
47555277542 and 47561321590 each ended with 27 `MISSING VARIANT` lines while 47 producers were still
queued. The bound is the arithmetic that decides whether a fleet bump can merge at all.

## What Changes

- `_fanout_bound` takes the **engine chain** of the cell (`_engine_chains`) instead of the flat list of
  every wave budget: `min(FANOUT_MAX_MINUTES, max(cell budget, the chain of that cell's engine))`.
- `FANOUT_MAX_MINUTES` moves from 240 to 340, below the trigger job's window, so a real chain
  (longest measured fleet chain: 330 class minutes) is awaited instead of being capped into expiry.
- `.github/workflows/engine-build-pr-trigger.yml` raises the trigger job's `timeout-minutes` from 250
  to GitHub's 360-minute ceiling, which is what makes a 340-minute bound enforceable.
- The `[fan-out]` line names the number of engine chains and the longest chain, so the report says what
  the wave actually waits on.
- Verdict semantics are unchanged: a cell that never reaches `success` still reports `MISSING VARIANT`
  and still reddens the leg (issue #3066). Only the arithmetic changes.

## Impact on existing specs

MODIFIES the `engine-bump-image-fanout` requirement "A fan-out cell's wait bound is queue-aware and
stays inside the trigger job window": the queue a cell is bound by is its engine's chain, not the sum
of the whole wave.
