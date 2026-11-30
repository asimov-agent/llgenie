## Why

`make ci-monitor-triage` is the mandated first action of every host monitor tick (issues #3013, #3019). On a board with 31 open PRs it exceeded a 300-second foreground timeout on 2026-11-30 and only completed with a 600-second limit: the triage loop does 2–3 completed-run reads per PR with no bound. A tick that times out here files no failure issues at all.

## What Changes

- Bound the number of `run_failure_reactor.route` calls a single triage tick may make (`--max-routes`, default from the Makefile).
- When the bound is reached, stop routing and print one `TRIAGE-PARTIAL` verdict line naming the remaining incident count and the next PR number to resume from.
- Accept `--cursor` so a following invocation resumes past the PRs already routed, with marker dedupe preserving idempotence.
- Wire both knobs into the `ci-monitor-triage` make target via `CI_MONITOR_MAX_ROUTES` / `CI_MONITOR_CURSOR`.

## Capabilities

### New Capabilities

- `ci-monitor-triage`: bounded, resumable routing of monitor incidents to the run-failure reactor.

### Modified Capabilities

(none)

## Impact

`scripts/ci_monitor.py` (`triage_incidents`, `main`), `mk/bots.mk` (target recipe), `tests/test_ci_monitor.py` (two new hermetic tests). Snapshot mode (`make ci-monitor`) is unchanged and byte-stable; triage keeps dispatching nothing and rerunning nothing (AGENTS.md queue-pumping ban).
