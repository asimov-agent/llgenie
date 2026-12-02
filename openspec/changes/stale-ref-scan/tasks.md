## Tasks

- [x] Implement `scripts/stale_ref_scan.py` with the two guards (ancestor of main, open PR head) and the `scan`/`gc` actions (proven: make -s stale-ref-scan rc=0 '72 stale branch ref(s)' at head 88119105640d622978ad71569f461f1946df8df5)
- [x] Cover the guards in `tests/test_stale_ref_scan.py`, discovered by the hermetic unit suite (proven: pytest tests/test_stale_ref_scan.py -q rc=0 '3 passed' at head 88119105640d622978ad71569f461f1946df8df5)
- [x] Wire the target in `mk/security.mk`, declare it `.PHONY`, and document it in `docs/BOTS.md` (proven: make -s check-wiring rc=0 '536 documents' at head 88119105640d622978ad71569f461f1946df8df5)
- [x] Validate the change and run the lane gates before push (proven: make -s openspec-validate NAME=stale-ref-scan rc=0 'Change stale-ref-scan is valid' at head 88119105640d622978ad71569f461f1946df8df5)
