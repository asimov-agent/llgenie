# Proposal: soul-skill-authority

## Why

Issue #3488: at `main`, `agents/README.md` declares the tree the source of truth for a
lane's `SOUL.md` and `skills/`, but defines no precedence when the two versioned
artefacts inside one lane's tree disagree. The gates are byte-only (sync parity, not
internal consistency), so a live contradiction — SOUL says "arm auto-merge", the lane's
SKILL says "never arm" (#3484) — passes every CI check. PR #3489 closed unmerged, so
the rule was never written.

## What changes

- `agents/README.md` gains the precedence clause: within a lane's tree, `SOUL.md` is
  authoritative for lane rules; skills must not restate SOUL-governed rules in
  contradictory terms; rule changes update every versioned restatement in the lane in
  the same issue + PR.
- `docs/BOT-FLEET.md`'s layer table mirrors the clause and names the verification
  boundary: byte gates prove tree-to-live parity, not internal agreement.
- Both docs cross-reference #3484 and #3454 (as full URLs) as the observed instances.
- No `SOUL.md`/`SKILL.md` behaviour text changes in this vehicle; the instance fixes
  stay with their owners.
