# The notes and post legs read the vehicle head cache (#5919)

**Verified against:** `openspec/changes/vehicle-cache-notes-post/specs/acceptance-evidence/spec.md`

The audit sweep has three legs. The audit leg measures every closing PR head once and writes a
per-head record (issue #5912); the notes and post legs consumed only the roster and never read
that record, so the verdict the audit derived was re-derived downstream.

**Decisions**

- The head record now carries the derived verdict alongside the raw rows: `judged_reds` and
  `unjudged`, written by `vehicle_census` at the moment it judges the head.
- `cached_vehicle_reds(roster, cache_path)` is the shared reader. It returns a verdict only for a
  head the cache actually holds — a missing record is not a verdict, and the legs fall back to the
  roster rows in that case.
- `notes` renders the vehicle section from the cached verdict; `post` skips an issue whose only
  finding is a vehicle the cache reports green, and prints the reason in its tally.
- Both make targets pass `--vehicle-cache "$(AUDIT_OUT)/vehicle-cache.json"`, so the CLI wiring
  exercises the shared memory rather than leaving it unused.

**Status:** four hermetic scenarios in `tests/test_audit_acceptance_ticks.py` cover the storage,
the notes leg, the post leg and the no-record fallback (32 passed in that module). The legs do
not touch GitHub for a head the cache answers: the tests monkeypatch `head_checks`,
`_head_check_rows` and `head_green` to raise.
