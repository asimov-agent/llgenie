## Why

Every fleet document (`docs/ARCHITECTURE.md`, `docs/BOT-FLEET.md`, `docs/FLEET-SOP.md`, `docs/BOTS.md`)
asserts counts it measured on one commit, and `make check-fleet-docs-freshness` (issue #6217) reddens a
document whose asserted count no longer matches the tree. Nothing in the repository rewrites those
numbers, so every lane that adds a make target, a workflow or an entity page had to hand-edit four
documents. In one sweep, lanes that re-stamped the sha without re-counting left 24 stale census claims
behind: the gate caught them, and each lane rediscovered the same fix.

## What Changes

- Add `make fleet-docs-stamp`: a renderer that re-derives every denominator from the tree and rewrites
  the `Measured <date> against <sha>` line and the `<!-- fleet-measure: ... -->` claim block in place.
- `check-fleet-docs-freshness` findings now name the repair target instead of leaving the reader to find it.

## Out of Scope

- Re-rendering the census prose in `docs/ARCHITECTURE.md` beyond the stamp and claim block.
