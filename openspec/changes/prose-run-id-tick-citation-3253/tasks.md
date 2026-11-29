# Tasks — prose run-id tick citation (#3253)

- [x] Broaden `RUN_ID` in `scripts/check_pr_acceptance.py` to detect canonical `run=<id>` plus prose `run <id>`, `CI run <id>` and `run #<id>`; keep the id numeric and exclude shas/bare issue cites; keep `run=` as the emitted spelling.
- [x] Route every detected id through `live_run_state` (red/unreadable/unfinished/green-head/stale-head) and name a claimed job's id + live conclusion when a green job sits inside a failed run.
- [x] Keep the sole-vehicle PR-body gate canonical-only (no live lookup there), so broadening detection cannot weaken it.
- [x] Add #3170/#3186-shaped regression tests: 5 prose citations red after the fix (0 before), all four spellings, green run at measured head and ancestor clean, and red-run job detail; run `python3 scripts/unit_tests.py run` focused on the acceptance gate.
- [x] Ship `agent-wiki/2026-11-29-prose-run-id-tick-citation-3253.md`, the one-row `docs/changes.d/2026-11-29-prose-run-id-tick-citation-3253.md` fragment and the regenerated `CHANGES.md` row (#1123), using `$HOME` in prose.
- [x] Verify `make lint`, `make test-unit`, `make ci-lint`, `make check-docs`, `make check-pr-acceptance` and `make openspec-validate NAME=prose-run-id-tick-citation-3253` at the pushed head; open one ready-for-review PR closing #3253 with the measured head sha and run id in the finish bookend.
