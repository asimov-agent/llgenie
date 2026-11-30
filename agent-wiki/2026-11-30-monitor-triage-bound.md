# 2026-11-30 — bound and resume the monitor triage sweep (issue #3413, PR #3417)

## What was verified

- On the 2026-11-30 tick at main `252b5672`, `make ci-monitor-triage` returned `exit_code=124` at a 300s foreground timeout; the same command with a 600s limit completed `rc=0` with 2 MAIN / 11 QUEUED / 31 PR routes.
- The cost was the unbounded per-head routing loop, not the snapshot: `make ci-monitor` returns a byte-stable snapshot quickly.
- The new tests drive a recorded three-PR board through the injected `Fetch` seam with zero network; a cap of one routes exactly one incident, and the resumed tick with that cursor neither re-routes the first PR nor files a duplicate.

## Decision

`--max-routes` (default 12) bounds reactor calls per tick; when reached, one `TRIAGE-PARTIAL remaining=<n> next=<pr>` line names the resume cursor. `--cursor` skips PR numbers already routed. Snapshot mode is untouched, and triage still dispatches and reruns nothing (AGENTS.md queue-pumping ban). No cancelled-run incident policy changed — that belongs to #858 / #3048.

## Status

OpenSpec change `monitor-triage-bound` validates; `tests/test_ci_monitor.py` 27 passed in `llgenie/test:latest`; `make lane-preflight` OK (7 gates). The full `make test-unit` sweep was started but exceeded this tick's foreground budget; PR CI is its verification. PR #3417 opened against upstream `main`.
