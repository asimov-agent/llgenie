# Tasks: scanner-deferral-reverify

- [x] Record locally built scanner refs in `_DEFERRAL_BUILT` (`scripts/security_scan.py`)
- [x] Resolve an already-built ref through the deferral verification, not a registry query
- [x] Prove the deferral survives a second resolution of the same ref (`test_a_deferral_built_ref_is_not_re_verified_against_the_registry`)
- [x] Prove a registry-served ref whose digest moved still stops the scan (the moved-tag and stale-copy tests)
- [x] Verify locally before pushing: `make lint`, `make openspec-validate NAME=scanner-deferral-reverify`, `make check-docs`, `pytest tests/test_security_scan.py`
