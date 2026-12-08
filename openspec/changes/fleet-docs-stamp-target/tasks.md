# Tasks

- [x] Add `stamp(root, ref)` to `scripts/fleet_docs_freshness.py`: rewrite each fleet document's `Measured <date> against <ref> <sha>` line and its `<!-- fleet-measure: ... -->` block from the derived census
- [x] Wire `make fleet-docs-stamp` in `mk/gates.mk` with the `## CI:` description convention
- [x] Name the repairing target in the `stale-count` finding text
- [x] Cover stamp, idempotence, and the repair hint in `tests/test_fleet_docs_freshness.py`
- [x] Stamp the four fleet documents on this lane's own head
- [x] Record the lane in `agent-wiki/` and `docs/changes.d/`, rebuild index/graph/changes-index
- [x] Prove the gate is green at the head: `make -s check-fleet-docs-freshness` and `make -s fleet-docs-stamp`
- [x] Widen `MEASURED_RE` in `scripts/fleet_sop.py` to the ref spelling the stamp writes and pin all three spellings plus the no-sha refusal in `tests/test_fleet_sop.py`
- [x] Classify `fleet-docs-stamp` in `scripts/issue_bot_gates.py::DEFERRED` with a reason and pin it in `tests/test_issue_bot_gates.py`
