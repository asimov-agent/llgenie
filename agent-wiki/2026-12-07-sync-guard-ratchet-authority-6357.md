# The sync guard now reads the budget ratchet's own row

Verified against `openspec/changes/sync-guard-ratchet-authority/` on 2026-12-07, issue #6357.

**What was measured.** `make check-agents-budget` is a shrink-only ratchet against
`data/agents-budget-baseline.json`; `make sync-agent-profile PROFILE=<p> CHECK=1` refused any tree
copy smaller than the live profile's file. On the documentation-maintainer SOUL, compressing 191
lines to the recorded 180 made the budget gate green and the sync rc=2 ("tree 24006 b vs live 24169
b"). PRs #6348 and #6223 each had to carry a measured `SYNC-BLOCKED:` line to get past the guard.

**Key decisions.** The authority is the recorded row, not a size ratio. `scripts/agent_profile_sync.py`
imports the ratchet's own `load_baseline`/`measure`/`measured_of` and adds one predicate,
`ratchet_authorised(root, rel)`: a file is blessed only when it has a baseline row AND the tree
measures exactly that row. `shrinks()` returns only the unauthorised shrinks, so every refusal that
existed before keeps its meaning; `write()` prints `COMPRESSED` naming both sizes and proceeds;
`check()` and `truncation_report()` separate `compressed` from `truncated` so `SYNC-BLOCKED:`
evidence is demanded only for a real truncation. Re-recording stays `make agents-budget-baseline`.

**Current status.** Six tests in `tests/test_sync_ratchet_authority.py` cover sync on the row, cut
below the row, no row at all, the `check()` wording, the baseline re-record and growth past a shrunken
row; `make check-agents-budget` is green at the head and the documentation-maintainer SOUL sits
exactly on its recorded 180-line row.

Related record: [[2026-12-06-agents-budget-6205]]
