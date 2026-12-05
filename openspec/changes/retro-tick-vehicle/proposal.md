# Proposal: retro-tick-vehicle

## Why

Issue #3528 put a vehicle guard in the acceptance write-back: a tick is refused when the PR that
closes the issue has a completed red check at its live head. That guard is forward-only. Ticks
written **before** it landed are still on the board, and the audit lane (`make audit-ticks`,
`scripts/audit_acceptance_ticks.py`, issues #2288/#2631/#3425) only asks whether a *cited run* was
green. A criterion can therefore read `- [x]` with a green cited run while the PR that actually
closed the issue merged with a red lane — the exact shape #3528 refuses to write today.

Measured shape (from #3528): issue #3422 carried 4/4 `- [x]` criteria while its closing PR's `CI`
run 46440659548 concluded `failure` at head `621066e9648ccab110533f2e7b3e9e40eac336cb`, with
`linux / lint` job 142145688869 red on `_secret-scan-history`. Nothing in the audit corpus notices
that, because the audit never reads the closing vehicle.

## What changes

- The audit gains a **vehicle leg**: for every closed issue carrying a ticked criterion, resolve the
  PR(s) whose body closes it (`closes|fixes|resolves #N`, the same adjacency the closing gate
  requires), read the check-runs at that PR's head, keep only the newest attempt per check name, and
  flag the issue when any completed check concluded `failure`, `cancelled` or `timed_out`.
- A flagged issue is **annotated, not rewritten**: the existing append-only `SUPERSEDE-2288` note
  renderer gains a `closing vehicle` block naming the PR, the head sha and each red check with its
  conclusion. Ticks stay as written; the board gains the evidence the tick is missing.
- The census (`vehicle-red issues`, `criteria on a vehicle that never went green`) is printed by
  `audit` and stored in the roster, so the sweep is reproducible from `make audit-ticks`.
- In-flight checks (`queued`, `in_progress`) are not red, and an unreadable wire is reported as
  unreadable rather than as a clean vehicle — the same semantics as the #3528 guard.

## Design decisions

- **Annotate, never un-tick.** The audit lane is append-only by contract (#2631): rewriting a closed
  issue's body would destroy the tick's provenance and break the marker-idempotence that keeps the
  sweep from filing duplicates. A note that names the red vehicle gives a reviewer the same
  information without touching history.
- **One seam, no second implementation.** The vehicle read reuses the audit's `gh` JSON seam and the
  newest-attempt rule, so `audit`, the note renderer and the #3528 guard agree on what "red" means.
- **Scope is closed issues only** — the guard (#3528, PR #5910) covers open ones at write time.
