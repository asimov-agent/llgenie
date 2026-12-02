# Tasks: monitor-triage-bound

- [x] 1. Add `MAX_ROUTES_PER_TICK` and `max_routes` / `cursor` parameters to `triage_incidents`; count routes, stop at the cap, emit `TRIAGE-PARTIAL remaining=<n> next=<pr>`.
- [x] 2. Add `--max-routes` / `--cursor` CLI flags and pass them through `main()`; keep snapshot mode untouched.
- [x] 3. Wire `CI_MONITOR_MAX_ROUTES` / `CI_MONITOR_CURSOR` into the `ci-monitor-triage` recipe in `mk/bots.mk`.
- [x] 4. Add the two hermetic tests with Given/When/Then markers naming the spec scenarios.
- [x] 5. Record the change in `agent-wiki/`, `docs/changes.d/`, and `CHANGES.md`.
- [x] 6. Verify: `make openspec-validate NAME=monitor-triage-bound` exits 0, `tests/test_ci_monitor.py` 27 passed in `llgenie/test:latest`, `make lane-preflight` OK. (The full `make test-unit` sweep exceeded the tick's foreground budget; PR CI verifies the whole suite.)
