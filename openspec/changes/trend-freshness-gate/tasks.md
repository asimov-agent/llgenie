# Tasks

- [x] 1. `scripts/trend_staleness_issue.py` gains the `gate` mode: one `tlm.staleness_read()` call; drift -> ticket via the existing filing path (reuse `render_issue` + marker dedupe) -> 0; unreadable -> 2; filing failure -> 3; fresh -> 0.
- [x] 2. `mk/engines.mk` wires `trend-freshness-gate` (AGENTS.md: every CI-run command is a make target) and it is listed in `.PHONY`.
- [x] 3. `.github/workflows/ci-hf-live.yml`: the staleness step becomes `make trend-freshness-gate` with the dead `rc == 1` branch removed.
- [x] 4. `tests/test_trend_staleness_issue.py`: the four gate scenarios above (stubbed read, stubbed filing; logic real).
- [x] 5. `agent-wiki/2026-12-01-trend-freshness-gate.md` + its `docs/changes.d` row; issue #3700 acceptance mirrors the criteria.
- [x] 6. Verified pre-push: `make lint`, `make check-workflows`, `make check-wiring`, `make openspec-validate NAME=trend-freshness-gate`, and `pytest tests/test_trend_staleness_issue.py` exit 0 at the head.
