# Conflict-marker gate — a stray `>>>>>>>` in mk/bots.mk and the gate that now refuses it

Date: 2026-12-03 · Issue: [#5040](https://github.com/asimov-agent/llgenie/issues/5040) · PR: #5041

## What was verified against the spec

`specs/conflict-marker-gate/spec.md`'s `ADDED` requirements are each locked by a test in
`tests/test_check_conflict_markers.py`, which builds a temporary tree and points the gate at it:

- the exact shape that reached `main` — a `>>>>>>> 1c88475ea (...)` line between the
  `verify-closure:` header and its recipe — is a finding naming the file and line number;
- a clean tree passes;
- a bare `=======` setext heading is not a conflict (a real one brings a chevron);
- an indented marker inside a list literal is content, not an unresolved merge;
- a dated exception in `tests/fixtures/conflict-marker-exceptions.json` exempts its file, and an
  exception whose file no longer carries a marker fails as stale;
- the gate runs against the real repository and finds nothing (the `mk/bots.mk` line is gone);
- `make check-conflict-markers` sits in `scripts/ci_unit.py`'s `MAKE_SEQUENCE` immediately after
  `make check-file-hygiene`.

Gate runs on the tree: `make -s check-conflict-markers` → `OK`; `make -s lint` → LINT OK;
`make -s check-wiring` → OK (544 documents, 461 make targets); `make -s check-docs` → ok after both
targets were documented in `README.md` and `docs/ARCHITECTURE.md`;
`pytest tests/test_check_conflict_markers.py tests/test_ci_unit_stage.py tests/test_issue_bot_gates.py`
→ 25 passed in the `llgenie/test:latest` image.

## Key decisions

- Column-0 anchoring: a marker is only a conflict when it starts the line. Indented occurrences are
  string content, and flagging them would make the repo's own tests unwritable.
- A lone `=======` is not enough — markdown setext headings underline with `=`, so a finding needs a
  chevron in the same file.
- Exemptions are allowlist-driven and dated, like the file-hygiene fixture, and a stale exemption
  fails: an exemption cannot outlive its reason.
- The gate joins `ci-unit` (deferred in `issue_bot_gates.py` with its rationale) rather than
  `FAST_GATES`, which is #475's fixed list.

## Status

Branch `fix/bots-mk-conflict-marker`, OpenSpec change `bots-mk-conflict-marker`. `mk/bots.mk` is
clean, the gate and its tests are in place, and the docs record both targets.
