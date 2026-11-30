# Tasks — security-handoff-step-presence-3418

Issue: [#3418](https://github.com/asimov-agent/llgenie/issues/3418)

- [x] 1. OpenSpec change created with `make openspec-new NAME=security-handoff-step-presence-3418`; proposal + spec + this checklist written before the code edit.
- [x] 2. `scripts/security_scan.py::check()` asserts the four handoff targets on an executed command line (inline `run: make X` or a bare line in `run: |`), preserving the #2706/#3157/#3347 owners and citing #3418; no policy/allowlist/trigger change.
- [x] 3. `tests/test_security_scan.py`: deterministic negative controls for all four deletions (gate reds, names the step and issue) plus a green control for the unmodified workflow, an added unrelated step and a mention-only comment. SUBSET, no exact roster.
- [x] 4. `agent-wiki/2026-11-30-security-handoff-step-presence-3418.md` + one-row `docs/changes.d/` fragment; `python3 scripts/changes_index.py check` and `make check-docs` green.
- [x] 5. Verification at the done-claim: `make check-security-scan check-security-issues check-docs lint`, `make openspec-validate NAME=security-handoff-step-presence-3418`, and `pytest tests/test_security_scan.py` (87 passed) green at the fixing head; sabotage harness reds on all four deletions. The full CI unit matrix and one ready-for-review PR closing #3418 with current AGENTS/BASE stamps are recorded in the PR body. No merge, no push to main.
