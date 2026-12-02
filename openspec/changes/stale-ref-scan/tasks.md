## Tasks

- [ ] Implement `scripts/stale_ref_scan.py` with the two guards (ancestor of main, open PR head) and the `scan`/`gc` actions — proven by the unit test below.
- [ ] Cover the guards in `tests/test_stale_ref_scan.py`, discovered by the hermetic unit suite (`scripts/unit_tests.py` selects every `tests/test_*.py`).
- [ ] Wire the target in `mk/security.mk`, declare it `.PHONY`, and prove `make check-wiring`, `make openspec-validate` and `make lane-preflight` pass.
