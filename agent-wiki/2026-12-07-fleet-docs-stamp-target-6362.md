# The fleet census gate now ships its own repair

**Issue:** #6362 · **PR:** #6363 · **Date:** 2026-12-07

`make check-fleet-docs-freshness` (issue #6217) re-derives the fleet census from the tree and reddens a
fleet document that asserts a number the tree no longer supports. It could only complain: the only
verbs in `scripts/fleet_docs_freshness.py` were `check` and `report`, so every lane that moved the
census repaired the four fleet documents by hand. Measured on `origin/main` `7f6b5f043`: four findings
of the form `stale-count: docs/ARCHITECTURE.md asserts make-targets=503, the tree says 517`.

The gate now owns the repair. `scripts/fleet_docs_freshness.py` gained `stamp(root, ref, sha)`, which
rewrites each fleet document's `Measured <date> against <ref> <sha>` line and its
`<!-- fleet-measure: ... -->` block from the derived census; `mk/gates.mk` wires it as
`make fleet-docs-stamp`, and a `stale-count` finding ends with `repair: make fleet-docs-stamp`.

Verified: `tests/test_fleet_docs_freshness.py` — 9 passed, covering stamp, its idempotence, and the
repair hint; `make -s fleet-docs-stamp` then `make -s check-fleet-docs-freshness` rc=0 on this head.

The stamp and the SOP gate disagreed on the same line. `scripts/fleet_docs_freshness.py::MEASURE_RE`
accepts any backticked ref, while `scripts/fleet_sop.py::MEASURED_RE` read only a bare sha or the
literal `origin/main`. Every lane that stamped against `HEAD` therefore failed
`test_fleet_sop.py::test_the_shipped_sop_matches_the_shipped_tree` — nine open lanes red on one
assertion (measured: `[fleet-sop] 1 finding(s): sections: measured — the SOP names no Measured <date>
against <sha> reference`, rc=2). `MEASURED_RE` now accepts the ref the writer writes, and the pin in
`tests/test_fleet_sop.py` covers all three spellings plus the no-sha refusal. The new target also
needed its place in the gate roster: `fleet-docs-stamp` entered `ci-unit` unclassified, which is the
#475 finding `test_the_real_tree_is_wired` reports, so it is DEFERRED with a reason (it is a write, not
a read-only gate) and pinned by `tests/test_issue_bot_gates.py`.

## Links

- [[2026-12-07-fleet-docs-freshness-6217]]
- [[2026-12-06-agent-model-chain-probe]]
