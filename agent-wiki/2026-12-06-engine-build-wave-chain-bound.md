# 2026-12-06 — a bump wave is bounded by its engine chain (#6178)

**Verified against the spec.** `openspec/changes/engine-build-wave-chain-bound/specs/engine-bump-image-fanout/spec.md`
modifies the fan-out bound requirement: when more than one cell dispatches, a cell is bounded by
`min(FANOUT_MAX_MINUTES, max(cell budget, the chain of its own engine))`, not by the sum of every
budget in the wave.

**What was measured.** On the fleet bump (PR #6152, head `dc989b2791d8bfa9aa889f8331218388a6fb0d92`) the
wave is 27 cells across 14 engines. `_fanout_bound` gave every cell `min(240, 2250) = 240` minutes, and
the trigger job itself timed out at 250 minutes; runs 47552279382, 47551342811, 47555277542 and
47561321590 each ended with 27 `MISSING VARIANT` lines while 47 producers were still queued. The longest
engine chain in that wave is llama.cpp's four variants (60+60+150+60 = 330 class minutes); producers that
did run took 44.5, 70.0 and 87.6 minutes.

**Key decisions.**

- The chain is the set of publishes the cell's engine has queued in this wave. Issue #6179 is what makes
  that true: publishes share a concurrency group per engine, so a `sglang/cuda` build never waits behind
  llama.cpp's work.
- `FANOUT_MAX_MINUTES` moves 240 → 340 and the trigger job's `timeout-minutes` 250 → 360 (GitHub's
  ceiling). A ceiling that always bites is not a bound; the longest fleet chain must be awaitable.
- Verdict semantics are untouched: a cell that never reaches `success` still reports `MISSING VARIANT`
  and still reddens the leg (#3066). Only the arithmetic that decides when a cell has run out of time
  changes.

**Current status.** `pytest tests/test_engine_build_trigger.py` runs 60 hermetic cases (three new: the
chain helper, the two-engine wave, the ceiling) and exits 0; `make openspec-validate
NAME=engine-build-wave-chain-bound` exits 0. The fan-out line now prints the number of engine chains and
the longest chain instead of a bare dispatch count.
