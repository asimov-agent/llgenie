# Tasks: retro-tick-vehicle

- [x] 1. `scripts/audit_acceptance_ticks.py` gains the vehicle leg: `closed_prs`,
      `closing_prs` (adjacency-only, one entry per PR), `head_checks` (newest attempt per
      check name, `queued`/`in_progress` skipped, `None` when unreadable) and
      `vehicle_census`, wired into `audit()` with the SUPERSEDE-coverage filter and the
      `vehicle_red` / `vehicle_criteria` / `vehicle_unreadable` roster keys.
      Proven: `pytest tests/test_audit_acceptance_ticks.py -q` rc=0 (18 passed) and
      `make -s audit-ticks` rc=2 on the live board while findings existed (red is the
      report, not a crash).
- [x] 2. `render_supersede_note()` gains the `vehicle=` block naming PR, head and red
      checks; `notes()`/`post()` iterate stale ∪ vehicle-red, append-only, marker-idempotent.
      Proven: `pytest tests/test_audit_acceptance_ticks.py -q` rc=0 including
      `test_the_note_names_the_vehicle_and_stays_append_only`.
- [x] 3. `tests/test_audit_acceptance_ticks.py` pins adjacency, newest-attempt,
      in-flight-not-red, unreadable-not-clean, green-run-on-red-vehicle, the
      vehicle-red-with-no-stale-tick loop that closes on itself, and (issue #3425) a
      narrative-only tick with no vehicle to read.
      Proven: 18 passed rc=0.
- [x] 4. The leg ran on the live board and converged: measured at head
      `73259ae6bef66cadb920ecce7e972abc53793857` (pre-#3425 counting) — 2,647 closed
      issues paged, 502 run-citing ticks, 3 unsuperseded stale ticks across 3 issues,
      4 vehicle-red closing PRs across 3 issues (#1558 → PRs #1696/#1568, #1915 → PR
      #1933, #3469 → PR #3478), 0 unreadable heads; `make audit-ticks-notes` rendered 5
      notes and `make audit-ticks-post` posted 5 with 0 skipped. Re-measured on the same
      board with main's proven-marker counting (issue #3425): 2,647 closed issues, 472
      proof-citing criteria, 0 stale, 0 vehicle-red, 164 superseded across 42 issues, 0
      unreadable — `make -s audit-ticks` rc=0.
- [x] 5. Docs pairing: `agent-wiki/2026-12-05-retro-tick-vehicle-5911.md`,
      `docs/changes.d/2026-12-05-retro-tick-vehicle-5911.md`, `docs/BOTS.md` target table
      and `docs/ARCHITECTURE.md` census line; `make -s changes-index` rc=0 (1200
      fragments), `make -s check-docs` rc=0, `make -s lint` rc=0.
- [x] 6. `make openspec-validate NAME=retro-tick-vehicle` rc=0 and
      `make -s lane-preflight` rc=0 on this branch.
