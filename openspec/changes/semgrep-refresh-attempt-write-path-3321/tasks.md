# Tasks: semgrep-refresh-attempt-write-path (#3321)

- [x] 1.1 Add the pure `record_attempt()` writer with explicit disposition and a `record` CLI command in `scripts/semgrep_rules.py`; route `docs()` through it.
- [x] 1.2 Add `make semgrep-rules-refresh-attempt` (RUN_ID, RULES_SHA, DISPOSITION, optional ATTEMPTED_AT) wiring the CLI through the Makefile.
- [x] 1.3 Add an unconditional attempt-record step to `.github/workflows/semgrep-rules-refresh.yml` that lands the record through its own branch/PR, independent of the re-pin PR; never push `main`.
- [x] 2.1 Generate the `2026-11-15` / run `43721534263` / sha `38d0935c…` row with the writer, disposition `unmerged`, and mark the landed row with its disposition.
- [x] 2.2 Extend `refresh_attempt_problems()` to name explicit-unmerged attempts inside `RULES_BASELINE_DAYS` with run id and sha; keep the hard red for a newer-than-committed attempt and print the advisory report-only in `check()`.
- [x] 3.1 Add pytest coverage of the real writer and reader functions for both the unlanded and landed branches, including the deterministic replay fixture.
- [x] 3.2 Add the agent-wiki note + `docs/changes.d` row + rendered `CHANGES.md` for the behavioural change; leave policy, allowlists, `RULES_BASELINE_DAYS`, digests, rule pack and inline carves byte-identical.
- [x] 4.1 Verify: `pytest tests/test_semgrep_refresh_attempts.py -q`, `python3 -c 'import scripts.security_scan as s; print(s.refresh_attempt_problems())'`, `make check-security-scan check-docs check-issue-bodies`, `make openspec-validate NAME=semgrep-refresh-attempt-write-path-3321`.
