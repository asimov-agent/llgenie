# Tasks: sync-guard ratchet authority (issue #6357)

- [x] Read `scripts/agent_profile_sync.py` and `scripts/agents_budget.py` and pin the exact
  contradiction (budget green, sync rc=2 on the same file)
- [x] Add `ratchet_authorised(root, rel)` to `scripts/agent_profile_sync.py`, importing the ratchet's
  own `load_baseline`/`measure`/`measured_of` rather than restating them
- [x] Split the shrink detection into authorised and unauthorised (`_shrink_rows`,
  `authorised_shrinks`, `shrinks`) so every existing refusal keeps its meaning
- [x] Print a `COMPRESSED` note in `write()` naming tree bytes, live bytes and the recorded row
- [x] Separate `compressed` from `truncated` in `check()` and `truncation_report()`
- [x] Write `tests/test_sync_ratchet_authority.py` covering: sync on the row, cut below the row, no
  row at all, `check()` wording, the baseline re-record, growth past a shrunken row, and the wiring
- [x] Name the corpus gates in the owning profile's SOUL (`agents/llgenie-documentation-maintainer/SOUL.md`)
- [x] Document the rule in `docs/BOTS.md` and record the change as a dated wiki note plus a
  `docs/changes.d/` row
- [x] Verify at the head before pushing: `make -s check-agents-budget` rc=0,
  `make -s sync-agent-profile PROFILE=llgenie-documentation-maintainer CHECK=1` names the compression,
  `~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_sync_ratchet_authority.py -q` rc=0,
  `make openspec-validate NAME=sync-guard-ratchet-authority` rc=0, `make lane-preflight` rc=0
