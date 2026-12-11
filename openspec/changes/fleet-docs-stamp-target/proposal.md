## Why

`make check-fleet-docs-freshness` (issue #6217) re-derives the fleet census from the tree and reddens when a fleet document asserts a number the tree no longer supports. Measured on `origin/main` `7f6b5f043`: a lane that adds make targets fails with `stale-count: docs/ARCHITECTURE.md asserts make-targets=503, the tree says 517`. The gate has only `check` and `report` subcommands — nothing in the tree writes the stamp back, so every lane repairs it by hand-editing four documents, and the finding text names no repair.

## What Changes

- `scripts/fleet_docs_freshness.py` gains a `stamp` verb that rewrites each fleet document's `Measured <date> against <ref> <sha>` line and its `<!-- fleet-measure: ... -->` claims from the current tree.
- `mk/gates.mk` wires it as `make fleet-docs-stamp`, the target the finding names.
- A `stale-count` finding ends with `repair: make fleet-docs-stamp`.
- The unit battery covers stamp, its idempotence, and the repair hint.
- `scripts/fleet_sop.py::MEASURED_RE` accepts the ref spelling the stamp writes (`origin/main`, `HEAD`,
  a branch), so the gate that inspects the line reads what the gate that writes it produced: a reader
  restricted to one spelling reddened nine open lanes on `test_the_shipped_sop_matches_the_shipped_tree`.
- `fleet-docs-stamp` is classified in `scripts/issue_bot_gates.py` (DEFERRED, with the reason), which
  `test_the_real_tree_is_wired` requires of every gate `ci-unit` runs (#475).

## Impact

- Affected specs: `fleet-docs-freshness` (ADDED requirements for the stamp verb).
- Affected code: `scripts/fleet_docs_freshness.py`, `mk/gates.mk`, `tests/test_fleet_docs_freshness.py`, the four fleet documents.
