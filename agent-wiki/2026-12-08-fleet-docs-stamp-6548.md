# 2026-12-08 fleet-docs-stamp (issue #6548, PR #PENDING)

## What was verified

`scripts/fleet_docs_freshness.py` gained a third mode, `stamp`, which re-derives profiles, workflows,
docs, entity pages and the `make -qp` roster from the tree and rewrites the `Measured <date> against
<sha>` line plus the `<!-- fleet-measure: ... -->` block in each of the four fleet documents.
`make fleet-docs-stamp` reported `re-stamped 4 document(s) to profiles=13 workflows=39 docs=11
entity-pages=13 make-targets=516` and `make check-fleet-docs-freshness` then exited 0. Three tests cover
the stale-repair, the missing-stamp and the idempotence cases.

## Key decision

The renderer is a repair target, not a gate: `check` still fails closed, and its findings now name the
target that fixes them. Stamping inside the gate would have mutated documents during CI.

## Status

Landed on `feat/fleet-stamp-renderer-6548`; the fleet census moves with the tree from here on.

Related record: [[2026-11-29-fleet-sync-runner]]
