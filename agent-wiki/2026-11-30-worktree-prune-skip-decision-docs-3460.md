# Worktree-prune documentation names the SKIP decision — 2026-11-30

## What changed

Measured at freshly fetched canonical `origin/main=483b38d2974260c468e62e03ccc976a8a454bf3f`
(AGENTS.md 109563 bytes / 1602 lines). `scripts/worktree_prune.py` declares its action vocabulary
at `:124` as `"prune" | "keep" | "skip"`: `plan()` emits `skip` at `:553` when a registered
worktree path has vanished, `render()` prints `skip <branch> — …` at `:659` and a
`skipped N vanished` count at `:671`, and `tests/test_worktree_prune.py:939` locks the behaviour.
The two governing paragraphs still described only KEEP for every non-prune case:
`docs/ARCHITECTURE.md:1434` said “Everything else is a KEEP with its reason printed …” and
`docs/BOTS.md:2831-2832` named only the kept cases.

Fix: both paragraphs now name KEEP **and** SKIP, with the vanished registered worktree as the
SKIP case (already gone, nothing deleted) and the `skipped N vanished` summary. The statement is a
subset relation — every action the planner can emit is named — not a count of outcomes, so the next
action added to `plan()` does not make the doc wrong again. No code, guard, test or existing change
record was touched.

## Why

This is an owner-mandated `CONFIRM=1` sweep: a vanished worktree is exactly what a bot cleanup
leaves behind, and the gate now reports it without aborting. A reader of the architecture or bots
doc had no name for that line and would either read `skip` as a KEEP or re-derive the crash that
#3334 fixed. The doc is the contract a future gate/test writer edits against, so a stale outcome
set is a live contradiction, not a historical note.

## Decisions

- **Subset, not an exact action count.** The sweep checks `emitted_actions <= documented_actions`
  (case-insensitive) against the source's own `Decision.action` declaration, so an added action
  reds the sweep until the doc names it, while an honest addition cannot be turned into a doc edit
  that merely changes a number.
- **This dispatch includes the note trio.** Issue #3460's fourth acceptance criterion literally
  asks for a diff of the two governing doc files only, but the owner's dispatch for #3460 names
  the note trio (agent-wiki note, `docs/changes.d/` row, rendered `CHANGES.md`) as IN scope and
  AGENTS.md requires a note indexed in `CHANGES.md` for a change. The existing #3334 note and its
  existing fragment are untouched; the only added files are this change's own trio.
- **No prune-code change, no merge, no push to `main`.** The PR closes #3460 and is left for review.

## Gates

- Subset sweep over `scripts/worktree_prune.py:124` against both docs: `ok: documented ⊇ emitted`
  with `['prune', 'keep', 'skip']`; the sentence “Everything else is a KEEP” is absent at the head.
- `python3 -m pytest tests/test_worktree_prune.py::test_a_vanished_worktree_path_is_reported_as_skipped_and_exits_zero -q`
  — 1 passed, rc=0 at the PR head.
- `make -s lint check-docs check-architecture-census check-wiring check-pr-authors check-issue-bodies
  check-pr-hygiene` — rc=0 at the reported head sha.

## Related

Issue #3460 (the doc-gap finding) · #3334 / #3340 (the gate fix that introduced `skip`) · #1123
(change → note → fragment loop) · #934 (one fragment per change).
