# Tasks: verify-closure-read-window

- [x] 1. Add the settle window to `scripts/verify_closure.py`: bounded re-reads of the PR state and of each closing reference, window/delay from `--window`/`--delay` or `VERIFY_CLOSURE_WINDOW`/`VERIFY_CLOSURE_DELAY`, every re-read printed (replay: `make check-package-layers` unaffected; the gate still refuses a reference open after the window).
- [x] 2. Tests in `tests/test_auto_merge.py`: settle-to-CLOSED green, `window=1` reproduces the false red, permanently-OPEN red after the window, PR state OPEN→MERGED verified, env knobs size the window (replay: `pytest tests/test_auto_merge.py -k "settle or window or reproduces or unbound"` rc=0, 9 passed).
- [x] 3. Replay the fixed gate against the live merged heads (replay: `python3 scripts/verify_closure.py verify --repo asimov-agent/llgenie --pr 5021 --window 6 --delay 1` rc=0, same for `--pr 5020`).
- [x] 4. Sync issue #5023's body to this change (Problem/Why/How/Benefit/AC/Technical) and record the measured numbers.
- [x] 5. Docs trio: `agent-wiki/` entry + `docs/changes.d/` fragment naming #5023; `make changes-index` rc=0; `make check-docs` rc=0.
- [x] 6. `make openspec-validate NAME=verify-closure-read-window` rc=0.
- [x] 7. Fast gates green at the head: `make lint` rc=0, `make check-workflows` rc=0, `make check-wiring` rc=0, `make check-docs` rc=0, `make lane-preflight` rc=0 (`preflight: OK`, 7 gates); the `test_auto_merge.py` battery green locally and the full unit battery owned by CI's `ci-unit`.
