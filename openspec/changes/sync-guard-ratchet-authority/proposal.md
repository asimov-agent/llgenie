# Proposal: let the sync guard read the ratchet's own record

## Why

`make check-agents-budget` is a shrink-only ratchet: a file may move **down** to the row recorded in
`data/agents-budget-baseline.json` (issue #6205). `make sync-agent-profile PROFILE=<p> CHECK=1`
refuses any tree copy smaller than the live profile's file, calling it a truncated seed (issue #791).
Measured on the documentation-maintainer SOUL at head `fe866ef7a52e948b29c64956ace1357503a0e0e9`
rebased on `c800cc4586aa9fc923369b7848c7d637fcbdfa6b`: compressing it from 191 lines to the recorded
180 makes the budget gate green and the sync rc=2 ("tree 24006 b vs live 24169 b"). A lane can satisfy
one gate or the other, never both — so PRs #6348 and #6223 each had to write a measured
`SYNC-BLOCKED:` line just to get past the guard, and the corpus stays permanently un-syncable.
Issue https://github.com/asimov-agent/llgenie/issues/6357.

## What Changes

- `scripts/agent_profile_sync.py` takes the ratchet's authority: a shrink is a **reviewed
  compression** when the file has a row in `data/agents-budget-baseline.json` **and** the tree
  measures exactly that row. `ratchet_authorised(root, rel)` is the single predicate, and
  `shrinks()` returns only the unauthorised ones, so every existing refusal keeps its meaning.
- `write()` prints a `COMPRESSED` line naming both sizes and the recorded row for every blessed
  shrink, then proceeds — the sync is not silent about the shortening it performed.
- `check()` and `truncation_report()` separate `compressed` from `truncated`, so
  `SYNC-BLOCKED:` evidence is only ever demanded for a real truncation.
- `make agents-budget-baseline` remains the verb that re-records a row after a verified shrink
  (issue #6205); the guard's authority is that recorded row, never a size ratio.
- The documentation-maintainer's SOUL names the corpus gates it runs, including the re-record verb.

## Impact

A lane that compresses duplicated prose lands and syncs in the same commit. The live profiles stop
carrying text the repository deliberately removed, and `make check-agent-profiles` becomes a signal
again instead of a permanent red. The truncation guard keeps its teeth: a tree below its recorded row,
or with no row at all, is still refused, naming both sizes.
