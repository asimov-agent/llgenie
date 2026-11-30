# Tasks: engine-install-line-coverage

- [x] 1. Add `is_installer_line()` in `scripts/engine_pins.py` and use it in both `_install_lines()` and `installer_lines()`; remove the whole-line `_EBUILD_SKIP` substring filter.
- [x] 2. Add the six previously skipped lines to `containers/engines/pin_exceptions.json`, each with the exact line, a non-empty reason and the owning image.
- [x] 3. Add pytest regressions in `tests/test_engine_pins.py`: independent raw-surface enumerator + subset assertion, cd-prefixed unlisted RED, bare unlisted RED, tracked declarations with reason/owner (Given/When/Then markers in each new test body).
- [x] 4. Prove at the fixing head: targeted pytest subset, `python3 scripts/engine_pins.py check` prints `N/N` with N = raw count, `make check-security-scan check-wiring check-docs lint`, `make openspec-validate`, `python3 scripts/changes_index.py check`, and a policy-value read-back.
- [x] 5. Docs: dated agent-wiki note + one-row `docs/changes.d` fragment, indexed in `CHANGES.md`.
