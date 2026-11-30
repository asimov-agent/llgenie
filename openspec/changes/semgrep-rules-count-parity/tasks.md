# Tasks: semgrep-rules-count-parity

- [x] 1. Add `SEMGREP_RULES` pack path constant + `semgrep_rule_count()` helper reusing
      `scripts/semgrep_rules.py::rules_count` in `scripts/security_scan.py`.
- [x] 2. Assert parity in `security_scan.check()`: RED naming both counts on mismatch and on a
      non-integer `rules_count`; leave the presence check and `rules_sha` content check intact.
- [x] 3. Add pytest controls in `tests/test_security_scan.py`: shrink-with-re-stamped-sha RED,
      non-integer RED, legitimate re-stamped extension GREEN, unmodified tree GREEN
      (Given/When/Then markers in each test body).
- [x] 4. Prove with real commands at the fixing head: targeted pytest subset in `llgenie/test`,
      `make check-security-scan check-security-issues`, `make lint`, `make check-docs`,
      `make openspec-validate`, `make check-import-roots`, `make check-package-layers`,
      `make check-wiring`, `make check-empty-files`, `make check-file-hygiene`,
      `make check-skill-code-parity`, `python3 scripts/changes_index.py check`.
- [x] 5. Docs: dated agent-wiki note + one-row `docs/changes.d` fragment, indexed with
      `python3 scripts/changes_index.py check`.
