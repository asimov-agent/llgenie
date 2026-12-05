# The tick audit now reads the closing vehicle (issue #5911, PR #5912)

## What was verified against the spec (`openspec/changes/retro-tick-vehicle/`)

- **The vehicle leg exists in the audit, not in a second tool.** `scripts/audit_acceptance_ticks.py`
  gained `closed_prs()` (GraphQL paging over `pullRequests(states:CLOSED)`), `closing_prs()` (issue →
  the PRs whose body carries an *adjacent* `closes|fixes|resolves #N`, the same adjacency
  `check_pr_closing.py` requires — a bare `#N` in prose is not a claim, and a PR named twice in one
  body counts once), `head_checks()` (the newest attempt per check name at that head, `queued`/
  `in_progress` skipped, `None` when the wire cannot be read) and `vehicle_census()`.
- **A green cited run is no longer enough.** `audit()` reports `vehicle-red closing PRs needing
  annotation` beside the stale count, and stores `vehicle_red`, `vehicle_criteria` and
  `vehicle_unreadable` in the roster; the exit code is 1 when either set is non-empty. Issues whose
  criteria are already quoted by a `SUPERSEDE-2288` note drop out of the denominator, so the sweep
  converges.
- **Annotation stays append-only.** `render_supersede_note()` — the one renderer — gained a
  `vehicle=` block naming the closing PR, its head sha and each red check with its conclusion. No
  issue body is edited and no tick is rewritten; `post()` iterates stale ∪ vehicle-red and remains
  marker-idempotent.
- **Live census** (`make audit-ticks`, repo `asimov-agent/llgenie`), measured twice on
  2026-12-05. Before annotation, at head `73259ae6` (the counting that predated the
  proven-marker reader): 2,647 closed issues paged, 502 ticked criteria citing a run, 3
  unsuperseded stale ticks across 3 issues, and 4 vehicle-red closing PRs across 3 issues
  (#1558 → PRs #1696/#1568, #1915 → PR #1933, #3469 → PR #3478) with 0 unreadable heads.
  `make audit-ticks-notes` rendered 5 notes and `make audit-ticks-post` posted 5 with 0
  skipped. Re-measured at head `e607014d`, on main's proven-marker counting (issue
  #3425): 2,647 closed issues, 472 proof-citing criteria, 0 stale, 0 vehicle-red, 164
  superseded across 42 issues, 0 unreadable — the sweep exits 0, so it converges.
- **Hermetic tests** (`tests/test_audit_acceptance_ticks.py`, 18 passing) pin: adjacency-only
  mapping, newest attempt wins, an unjudged check is not red, an unreadable head is not clean,
  a green cited run on a red vehicle is counted, the note carries the vehicle facts, a
  vehicle-red issue with no stale tick still gets a note that then covers it, and — under the
  #3425 proven-marker counting — a narrative-only tick has no vehicle to read.

## Key decisions

- **Annotate, never un-tick** — the audit lane is append-only by contract (#2631); destroying a tick's
  provenance would also break the marker idempotence that stops the sweep re-filing the same note.
- **Same "red" semantics as the forward guard (#3528, PR #5910)**: completed `failure`, `cancelled` or
  `timed_out` only; in-flight is not a verdict; unreadable is reported, never passed.
- **Closed issues only.** Open issues are guarded at write time by `scripts/acceptance_writeback.py`.

## Current status

The leg is implemented, tested and documented; the census ran against the live board and the notes
were posted. On `feat/retro-tick-vehicle` pending CI.
