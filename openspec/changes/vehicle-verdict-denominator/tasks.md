# Tasks: vehicle-verdict-denominator

- [x] The vehicle leg reads the judged set from `data/verdict-roster.json` through `scripts/verdict_roster.py` (`judged_denominator()` in `scripts/audit_acceptance_ticks.py`), with the cross-group edge declared in `scripts/package-layers.json`.
- [x] A check row is attributed to its workflow via the run link in the row, resolved against `gh api actions/runs?head_sha=<head>`; an unattributable red is counted, never dropped.
- [x] `vehicle_census()` returns `red`/`unjudged`/`unreadable`; `audit()` records `vehicle_unjudged` in the roster and prints the demoted line; only `red` drives the exit code.
- [x] `docs/BOTS.md` and the module docstring state the narrowed denominator and the counting method (`make check-docs` rc=0, `make lint` rc=0).
- [x] `make -s changes-index` renders the fragment for `agent-wiki/2026-12-05-vehicle-verdict-denominator-5913.md`; `make openspec-validate NAME=vehicle-verdict-denominator` passes.
- [x] The vehicle tests pass: an unjudged lane is demoted, a judged lane is still a finding, an unattributed red is never dropped, and an unreadable roster narrows nothing.
- [x] Pre-push proofs re-measured at the branch head before the PR is opened: `make lane-preflight` and `make -s audit-ticks`.
